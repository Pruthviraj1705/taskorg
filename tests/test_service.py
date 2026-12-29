from datetime import datetime, timezone

import pytest

from taskorg.errors import NotFoundError, ValidationError
from taskorg.service import (
    VIEW_ALL,
    VIEW_ARCHIVED,
    add_task,
    archive_tasks,
    find_task,
    list_tasks,
    search_tasks,
    tag_task,
)
from taskorg.store import Store

NOW = datetime(2026, 12, 20, 10, 0, 0, tzinfo=timezone.utc)
LATER = datetime(2026, 12, 21, 9, 0, 0, tzinfo=timezone.utc)
LATER_STAMP = "2026-12-21T09:00:00+00:00"


@pytest.fixture
def store() -> Store:
    s = Store()
    add_task(s, "Renew passport", ["admin", "urgent"], now=NOW)          # id 1
    add_task(s, "Scan receipts", ["admin"], "C:/docs/receipts", now=NOW)  # id 2
    add_task(s, "Call dentist", ["health"], now=NOW)                      # id 3
    return s


def ids(tasks) -> list[int]:
    return [t.id for t in tasks]


# --- add ---

def test_add_assigns_sequential_ids_and_advances_next_id():
    s = Store()
    first = add_task(s, "One", now=NOW)
    second = add_task(s, "Two", now=NOW)
    assert (first.id, second.id) == (1, 2)
    assert s.next_id == 3


def test_add_normalizes_tags_and_title():
    s = Store()
    task = add_task(s, "  Pay rent ", ["Urgent", "admin"], now=NOW)
    assert task.title == "Pay rent"
    assert task.tags == ["admin", "urgent"]


def test_add_invalid_title_leaves_store_unchanged():
    s = Store()
    with pytest.raises(ValidationError):
        add_task(s, "   ", now=NOW)
    assert s.tasks == []
    assert s.next_id == 1


def test_add_invalid_tag_leaves_store_unchanged(store):
    before = len(store.tasks)
    with pytest.raises(ValidationError):
        add_task(store, "Ok title", ["bad tag"], now=NOW)
    assert len(store.tasks) == before
    assert store.next_id == 4


# --- list ---

def test_list_default_shows_active_only(store):
    archive_tasks(store, [3], now=LATER)
    assert ids(list_tasks(store)) == [1, 2]


def test_list_archived_view(store):
    archive_tasks(store, [3], now=LATER)
    assert ids(list_tasks(store, view=VIEW_ARCHIVED)) == [3]


def test_list_all_view(store):
    archive_tasks(store, [3], now=LATER)
    assert ids(list_tasks(store, view=VIEW_ALL)) == [1, 2, 3]


def test_list_tags_use_and_logic(store):
    assert ids(list_tasks(store, tags=["admin"])) == [1, 2]
    assert ids(list_tasks(store, tags=["admin", "urgent"])) == [1]


def test_list_tag_filter_is_normalized(store):
    assert ids(list_tasks(store, tags=["ADMIN"])) == [1, 2]


def test_list_unknown_view_rejected(store):
    with pytest.raises(ValidationError, match="unknown view"):
        list_tasks(store, view="deleted")


def test_list_returns_tasks_sorted_by_id(store):
    assert ids(list_tasks(store, view=VIEW_ALL)) == [1, 2, 3]


# --- search ---

def test_search_matches_title_case_insensitively(store):
    assert ids(search_tasks(store, "PASSPORT")) == [1]


def test_search_matches_tag(store):
    assert ids(search_tasks(store, "health")) == [3]


def test_search_matches_path(store):
    assert ids(search_tasks(store, "docs")) == [2]


def test_search_no_match_returns_empty(store):
    assert search_tasks(store, "zzz") == []


def test_search_empty_query_rejected(store):
    with pytest.raises(ValidationError, match="cannot be empty"):
        search_tasks(store, "   ")


def test_search_respects_archive_view(store):
    archive_tasks(store, [1], now=LATER)
    assert search_tasks(store, "passport") == []
    assert ids(search_tasks(store, "passport", view=VIEW_ALL)) == [1]


def test_search_combines_with_tag_filter(store):
    assert ids(search_tasks(store, "admin", tags=["urgent"])) == [1]


# --- tag ---

def test_tag_add_normalizes_and_sorts(store):
    result = tag_task(store, 1, add=["Work"], now=LATER)
    task = result.tasks[0]
    assert task.tags == ["admin", "urgent", "work"]
    assert task.updated_at == LATER_STAMP
    assert result.notices == []


def test_tag_remove(store):
    result = tag_task(store, 1, remove=["urgent"], now=LATER)
    assert result.tasks[0].tags == ["admin"]


def test_tag_add_existing_is_noop_with_notice(store):
    result = tag_task(store, 1, add=["admin"], now=LATER)
    assert result.tasks[0].tags == ["admin", "urgent"]
    assert result.tasks[0].updated_at == "2026-12-20T10:00:00+00:00"
    assert len(result.notices) == 1


def test_tag_remove_absent_is_noop_with_notice(store):
    result = tag_task(store, 1, remove=["health"], now=LATER)
    assert result.tasks[0].updated_at == "2026-12-20T10:00:00+00:00"
    assert "does not have" in result.notices[0]


def test_tag_requires_add_or_remove(store):
    with pytest.raises(ValidationError, match="nothing to change"):
        tag_task(store, 1, now=LATER)


def test_tag_same_name_in_add_and_remove_rejected(store):
    with pytest.raises(ValidationError, match="both"):
        tag_task(store, 1, add=["work"], remove=["work"], now=LATER)


def test_tag_invalid_tag_leaves_task_unchanged(store):
    with pytest.raises(ValidationError):
        tag_task(store, 1, add=["two words"], now=LATER)
    assert find_task(store, 1).tags == ["admin", "urgent"]


def test_tag_unknown_id_raises(store):
    with pytest.raises(NotFoundError, match="no task with id 99"):
        tag_task(store, 99, add=["work"], now=LATER)


# --- archive ---

def test_archive_sets_timestamp(store):
    result = archive_tasks(store, [1], now=LATER)
    assert result.tasks[0].archived_at == LATER_STAMP
    assert result.tasks[0].is_archived


def test_archive_already_archived_is_noop_with_notice(store):
    archive_tasks(store, [1], now=NOW)
    result = archive_tasks(store, [1], now=LATER)
    assert result.tasks == []
    assert "already archived" in result.notices[0]
    assert find_task(store, 1).archived_at == "2026-12-20T10:00:00+00:00"


def test_archive_is_all_or_nothing(store):
    with pytest.raises(NotFoundError):
        archive_tasks(store, [1, 99], now=LATER)
    assert find_task(store, 1).is_archived is False


def test_archive_error_names_missing_ids(store):
    with pytest.raises(NotFoundError, match="99, 100"):
        archive_tasks(store, [99, 1, 100], now=LATER)


def test_archive_dedupes_ids(store):
    result = archive_tasks(store, [1, 1, 2], now=LATER)
    assert ids(result.tasks) == [1, 2]


def test_archive_restore_clears_timestamp(store):
    archive_tasks(store, [1], now=NOW)
    result = archive_tasks(store, [1], restore=True, now=LATER)
    assert result.tasks[0].archived_at is None
    assert result.tasks[0].updated_at == LATER_STAMP


def test_restore_active_task_is_noop_with_notice(store):
    result = archive_tasks(store, [1], restore=True, now=LATER)
    assert result.tasks == []
    assert "already active" in result.notices[0]


def test_archive_requires_at_least_one_id(store):
    with pytest.raises(ValidationError, match="at least one"):
        archive_tasks(store, [], now=LATER)


# --- find_task ---

def test_find_task_missing_raises(store):
    with pytest.raises(NotFoundError):
        find_task(store, 42)