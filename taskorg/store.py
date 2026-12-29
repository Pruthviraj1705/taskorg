"""Persistence: locate, load, and atomically save the JSON store.

Only this module touches the store file. Other modules pass data in and out.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from .errors import StoreError, ValidationError
from .models import Task, normalize_tags, validate_title

SCHEMA_VERSION = 1
STORE_ENV_VAR = "TASKORG_STORE"
_TASK_FIELDS = {"id", "title", "tags", "path", "created_at", "updated_at", "archived_at"}


@dataclass
class Store:
    next_id: int = 1
    tasks: list[Task] = field(default_factory=list)


def default_store_path() -> Path:
    return Path.home() / ".taskorg" / "tasks.json"


def resolve_store_path(
    flag: str | None, environ: Mapping[str, str] | None = None
) -> Path:
    """Pick the store path: --store flag, then TASKORG_STORE, then the default."""
    env = os.environ if environ is None else environ
    if flag is not None:
        if not flag.strip():
            raise ValidationError("--store path cannot be empty")
        return Path(flag).expanduser()
    from_env = env.get(STORE_ENV_VAR, "").strip()
    if from_env:
        return Path(from_env).expanduser()
    return default_store_path()


# --- serialization ---

def _task_to_dict(task: Task) -> dict[str, Any]:
    return {
        "id": task.id,
        "title": task.title,
        "tags": list(task.tags),
        "path": task.path,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "archived_at": task.archived_at,
    }


def _task_from_dict(raw: Any, position: int) -> Task:
    where = f"task #{position}"
    if not isinstance(raw, dict):
        raise StoreError(f"{where} is not an object")

    missing = _TASK_FIELDS - raw.keys()
    if missing:
        raise StoreError(f"{where} is missing fields: {', '.join(sorted(missing))}")

    task_id = raw["id"]
    if not isinstance(task_id, int) or isinstance(task_id, bool) or task_id < 1:
        raise StoreError(f"{where} has an invalid id: {task_id!r}")

    title, tags = raw["title"], raw["tags"]
    if not isinstance(title, str):
        raise StoreError(f"{where} has a non-text title")
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise StoreError(f"{where} has invalid tags (expected a list of text)")

    path = raw["path"]
    if path is not None and not isinstance(path, str):
        raise StoreError(f"{where} has an invalid path")

    for key in ("created_at", "updated_at"):
        if not isinstance(raw[key], str):
            raise StoreError(f"{where} has an invalid {key}")
    archived_at = raw["archived_at"]
    if archived_at is not None and not isinstance(archived_at, str):
        raise StoreError(f"{where} has an invalid archived_at")

    try:
        clean_title = validate_title(title)
        clean_tags = normalize_tags(tags)
    except ValidationError as exc:
        raise StoreError(f"{where} failed validation: {exc}") from exc

    return Task(
        id=task_id,
        title=clean_title,
        tags=clean_tags,
        path=path,
        created_at=raw["created_at"],
        updated_at=raw["updated_at"],
        archived_at=archived_at,
    )


# --- load / save ---

def load_store(path: Path) -> Store:
    """Read the store. A missing file is an empty store; a bad file is an error."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Store()
    except (OSError, UnicodeDecodeError) as exc:
        raise StoreError(f"cannot read store {path}: {exc}") from exc

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise StoreError(
            f"store {path} is not valid JSON (line {exc.lineno}). "
            "The file was left unchanged; restore it from a backup or move it aside."
        ) from exc

    if not isinstance(data, dict):
        raise StoreError(f"store {path} must contain a JSON object")

    version = data.get("schema_version")
    if version != SCHEMA_VERSION:
        raise StoreError(
            f"unsupported schema_version {version!r} in {path}; expected {SCHEMA_VERSION}"
        )

    next_id = data.get("next_id")
    if not isinstance(next_id, int) or isinstance(next_id, bool) or next_id < 1:
        raise StoreError(f"store {path} has an invalid next_id: {next_id!r}")

    raw_tasks = data.get("tasks")
    if not isinstance(raw_tasks, list):
        raise StoreError(f"store {path} must have a 'tasks' list")

    tasks = [_task_from_dict(raw, i) for i, raw in enumerate(raw_tasks, start=1)]

    ids = [t.id for t in tasks]
    if len(set(ids)) != len(ids):
        raise StoreError(f"store {path} contains duplicate task ids")
    if tasks and next_id <= max(ids):
        raise StoreError(
            f"store {path}: next_id ({next_id}) must be greater than every task id"
        )

    return Store(next_id=next_id, tasks=tasks)


def save_store(path: Path, store: Store) -> None:
    """Write the store atomically: temp file, fsync, then replace the target."""
    payload = {
        "schema_version": SCHEMA_VERSION,
        "next_id": store.next_id,
        "tasks": [_task_to_dict(t) for t in store.tasks],
    }
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

    temp_name: str | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            dir=path.parent, prefix=path.name + ".", suffix=".tmp"
        )
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
        temp_name = None  # now the real file; nothing to clean up
    except OSError as exc:
        raise StoreError(f"cannot write store {path}: {exc}") from exc
    finally:
        if temp_name is not None:
            try:
                os.unlink(temp_name)
            except OSError:
                pass