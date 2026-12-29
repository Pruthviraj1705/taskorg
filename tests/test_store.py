import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from taskorg.errors import StoreError, ValidationError
from taskorg.models import new_task
from taskorg.store import (
    SCHEMA_VERSION,
    Store,
    default_store_path,
    load_store,
    resolve_store_path,
    save_store,
)

NOW = datetime(2026, 12, 20, 10, 0, 0, tzinfo=timezone.utc)


def sample_store() -> Store:
    return Store(
        next_id=3,
        tasks=[
            new_task(1, "Renew passport", ["admin", "urgent"], now=NOW),
            new_task(2, "Scan receipts", path="C:/docs/receipts", now=NOW),
        ],
    )


def write_raw(path: Path, data) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


def valid_payload() -> dict:
    return json.loads(json.dumps({
        "schema_version": SCHEMA_VERSION,
        "next_id": 2,
        "tasks": [{
            "id": 1, "title": "Thing", "tags": ["work"], "path": None,
            "created_at": "2026-12-20T10:00:00+00:00",
            "updated_at": "2026-12-20T10:00:00+00:00",
            "archived_at": None,
        }],
    }))


# --- path resolution ---

def test_flag_wins_over_env(tmp_path):
    result = resolve_store_path("custom/a.json", {"TASKORG_STORE": "env.json"})
    assert result == Path("custom/a.json")


def test_env_used_when_no_flag():
    result = resolve_store_path(None, {"TASKORG_STORE": "env.json"})
    assert result == Path("env.json")


def test_blank_env_ignored_falls_back_to_default():
    assert resolve_store_path(None, {"TASKORG_STORE": "   "}) == default_store_path()


def test_default_path_when_nothing_set():
    assert resolve_store_path(None, {}) == Path.home() / ".taskorg" / "tasks.json"


def test_empty_flag_rejected():
    with pytest.raises(ValidationError, match="cannot be empty"):
        resolve_store_path("   ", {})


# --- loading ---

def test_missing_file_loads_as_empty_store(tmp_path):
    target = tmp_path / "nope.json"
    assert load_store(target) == Store()
    assert not target.exists()  # loading must not create the file


def test_round_trip_preserves_data(tmp_path):
    target = tmp_path / "tasks.json"
    original = sample_store()
    save_store(target, original)
    assert load_store(target) == original


def test_saved_file_has_schema_version(tmp_path):
    target = tmp_path / "tasks.json"
    save_store(target, Store())
    assert json.loads(target.read_text(encoding="utf-8"))["schema_version"] == SCHEMA_VERSION


def test_unicode_titles_round_trip(tmp_path):
    target = tmp_path / "tasks.json"
    store = Store(next_id=2, tasks=[new_task(1, "Café résumé", now=NOW)])
    save_store(target, store)
    assert load_store(target).tasks[0].title == "Café résumé"


def test_corrupt_json_raises_and_leaves_file_unchanged(tmp_path):
    target = tmp_path / "tasks.json"
    target.write_text("{not json", encoding="utf-8")
    with pytest.raises(StoreError, match="not valid JSON"):
        load_store(target)
    assert target.read_text(encoding="utf-8") == "{not json"


def test_top_level_must_be_object(tmp_path):
    target = tmp_path / "tasks.json"
    write_raw(target, [])
    with pytest.raises(StoreError, match="JSON object"):
        load_store(target)


def test_unknown_schema_version_rejected(tmp_path):
    target = tmp_path / "tasks.json"
    payload = valid_payload()
    payload["schema_version"] = 99
    write_raw(target, payload)
    with pytest.raises(StoreError, match="schema_version"):
        load_store(target)


def test_valid_payload_loads(tmp_path):
    target = tmp_path / "tasks.json"
    write_raw(target, valid_payload())
    store = load_store(target)
    assert store.next_id == 2
    assert store.tasks[0].title == "Thing"


def test_missing_task_field_rejected(tmp_path):
    target = tmp_path / "tasks.json"
    payload = valid_payload()
    del payload["tasks"][0]["title"]
    write_raw(target, payload)
    with pytest.raises(StoreError, match="missing fields: title"):
        load_store(target)


@pytest.mark.parametrize(
    "field, bad_value",
    [("id", "1"), ("id", True), ("id", 0), ("tags", "work"), ("title", 5)],
)
def test_wrong_task_types_rejected(tmp_path, field, bad_value):
    target = tmp_path / "tasks.json"
    payload = valid_payload()
    payload["tasks"][0][field] = bad_value
    write_raw(target, payload)
    with pytest.raises(StoreError):
        load_store(target)


def test_invalid_tag_in_file_rejected(tmp_path):
    target = tmp_path / "tasks.json"
    payload = valid_payload()
    payload["tasks"][0]["tags"] = ["two words"]
    write_raw(target, payload)
    with pytest.raises(StoreError, match="failed validation"):
        load_store(target)


def test_duplicate_ids_rejected(tmp_path):
    target = tmp_path / "tasks.json"
    payload = valid_payload()
    payload["tasks"].append(dict(payload["tasks"][0]))
    payload["next_id"] = 5
    write_raw(target, payload)
    with pytest.raises(StoreError, match="duplicate"):
        load_store(target)


def test_next_id_must_exceed_existing_ids(tmp_path):
    target = tmp_path / "tasks.json"
    payload = valid_payload()
    payload["next_id"] = 1  # but task id is 1
    write_raw(target, payload)
    with pytest.raises(StoreError, match="next_id"):
        load_store(target)


# --- saving ---

def test_save_creates_missing_parent_folders(tmp_path):
    target = tmp_path / "a" / "b" / "tasks.json"
    save_store(target, Store())
    assert target.exists()


def test_save_leaves_no_temp_files(tmp_path):
    target = tmp_path / "tasks.json"
    save_store(target, sample_store())
    save_store(target, sample_store())
    assert sorted(p.name for p in tmp_path.iterdir()) == ["tasks.json"]


def test_failed_replace_keeps_original_and_cleans_up(tmp_path, monkeypatch):
    target = tmp_path / "tasks.json"
    save_store(target, sample_store())
    original_text = target.read_text(encoding="utf-8")

    def boom(src, dst):
        raise OSError("simulated disk failure")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(StoreError, match="cannot write store"):
        save_store(target, Store())

    assert target.read_text(encoding="utf-8") == original_text
    assert sorted(p.name for p in tmp_path.iterdir()) == ["tasks.json"]