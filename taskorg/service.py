"""Business logic: operations on a Store.

No file I/O and no printing. Functions change the Store they are given
and return results; the CLI decides when to save and what to print.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable, Sequence

from .errors import NotFoundError, ValidationError
from .models import Task, new_task, normalize_tag, normalize_tags, utc_iso, validate_title
from .store import Store

VIEW_ACTIVE = "active"
VIEW_ARCHIVED = "archived"
VIEW_ALL = "all"
VIEWS = (VIEW_ACTIVE, VIEW_ARCHIVED, VIEW_ALL)


@dataclass
class Result:
    """Changed tasks plus human-readable notices, such as 'already archived'."""

    tasks: list[Task] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)


def _check_view(view: str) -> None:
    if view not in VIEWS:
        raise ValidationError(f"unknown view {view!r}; expected one of {', '.join(VIEWS)}")


def _in_view(task: Task, view: str) -> bool:
    if view == VIEW_ALL:
        return True
    if view == VIEW_ARCHIVED:
        return task.is_archived
    return not task.is_archived


def _matches_tags(task: Task, required: Sequence[str]) -> bool:
    """AND logic: the task must have every required tag."""
    return all(tag in task.tags for tag in required)


def _normalize_filter_tags(tags: Iterable[str]) -> list[str]:
    return normalize_tags(tags)


def find_task(store: Store, task_id: int) -> Task:
    for task in store.tasks:
        if task.id == task_id:
            return task
    raise NotFoundError(f"no task with id {task_id}")


def add_task(
    store: Store,
    title: str,
    tags: Iterable[str] = (),
    path: str | None = None,
    *,
    now: datetime,
) -> Task:
    """Create a task and advance next_id. Validation runs before any change."""
    task = new_task(store.next_id, title, tags, path, now=now)
    store.tasks.append(task)
    store.next_id += 1
    return task


def list_tasks(
    store: Store, tags: Iterable[str] = (), view: str = VIEW_ACTIVE
) -> list[Task]:
    _check_view(view)
    required = _normalize_filter_tags(tags)
    return [
        t for t in sorted(store.tasks, key=lambda t: t.id)
        if _in_view(t, view) and _matches_tags(t, required)
    ]


def search_tasks(
    store: Store,
    query: str,
    tags: Iterable[str] = (),
    view: str = VIEW_ACTIVE,
) -> list[Task]:
    """Case-insensitive substring match over title, tags, and path."""
    _check_view(view)
    needle = query.strip().lower()
    if not needle:
        raise ValidationError("search query cannot be empty")
    required = _normalize_filter_tags(tags)

    def hit(task: Task) -> bool:
        if needle in task.title.lower():
            return True
        if any(needle in tag for tag in task.tags):
            return True
        return task.path is not None and needle in task.path.lower()

    return [
        t for t in sorted(store.tasks, key=lambda t: t.id)
        if _in_view(t, view) and _matches_tags(t, required) and hit(t)
    ]


def tag_task(
    store: Store,
    task_id: int,
    add: Iterable[str] = (),
    remove: Iterable[str] = (),
    *,
    now: datetime,
) -> Result:
    """Add and/or remove tags on one task. Rejects bad input before changing anything."""
    add_tags = normalize_tags(add)
    remove_tags = normalize_tags(remove)
    if not add_tags and not remove_tags:
        raise ValidationError("nothing to change: give --add or --remove")
    overlap = set(add_tags) & set(remove_tags)
    if overlap:
        raise ValidationError(
            f"tag(s) given to both --add and --remove: {', '.join(sorted(overlap))}"
        )

    task = find_task(store, task_id)
    result = Result()
    current = set(task.tags)

    for tag in add_tags:
        if tag in current:
            result.notices.append(f"task {task_id} already has tag '{tag}'")
        else:
            current.add(tag)
    for tag in remove_tags:
        if tag not in current:
            result.notices.append(f"task {task_id} does not have tag '{tag}'")
        else:
            current.discard(tag)

    new_tags = sorted(current)
    if new_tags != task.tags:
        task.tags = new_tags
        task.updated_at = utc_iso(now)
    result.tasks.append(task)
    return result


def archive_tasks(
    store: Store,
    task_ids: Iterable[int],
    restore: bool = False,
    *,
    now: datetime,
) -> Result:
    """Archive (or restore) tasks. All-or-nothing: every ID is checked first."""
    ids = list(dict.fromkeys(task_ids))  # drop duplicates, keep order
    if not ids:
        raise ValidationError("give at least one task id")

    by_id = {t.id: t for t in store.tasks}
    missing = [i for i in ids if i not in by_id]
    if missing:
        names = ", ".join(str(i) for i in missing)
        raise NotFoundError(f"no task with id(s): {names}")

    result = Result()
    stamp = utc_iso(now)
    for task_id in ids:
        task = by_id[task_id]
        if restore:
            if not task.is_archived:
                result.notices.append(f"task {task_id} is already active")
                continue
            task.archived_at = None
        else:
            if task.is_archived:
                result.notices.append(f"task {task_id} is already archived")
                continue
            task.archived_at = stamp
        task.updated_at = stamp
        result.tasks.append(task)
    return result