from datetime import datetime, timezone

import pytest

from taskorg.errors import ValidationError
from taskorg.models import (
    MAX_TITLE_LENGTH,
    Task,
    new_task,
    normalize_tag,
    normalize_tags,
    validate_title,
)

FIXED_NOW = datetime(2026, 12, 20, 10, 0, 0, tzinfo=timezone.utc)


# --- validate_title ---

def test_title_is_trimmed():
    assert validate_title("  Renew passport  ") == "Renew passport"


@pytest.mark.parametrize("bad", ["", "   ", "\t\n"])
def test_empty_or_blank_title_rejected(bad):
    with pytest.raises(ValidationError, match="empty"):
        validate_title(bad)


def test_title_at_max_length_accepted():
    title = "x" * MAX_TITLE_LENGTH
    assert validate_title(title) == title


def test_title_over_max_length_rejected():
    with pytest.raises(ValidationError, match="200"):
        validate_title("x" * (MAX_TITLE_LENGTH + 1))


def test_length_is_checked_after_trimming():
    # 200 real characters plus surrounding spaces should still pass.
    title = "  " + "x" * MAX_TITLE_LENGTH + "  "
    assert validate_title(title) == "x" * MAX_TITLE_LENGTH


# --- normalize_tag ---

@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Urgent", "urgent"),
        ("  work  ", "work"),
        ("follow-up", "follow-up"),
        ("q3_2026", "q3_2026"),
        ("2026", "2026"),
    ],
)
def test_valid_tags_normalize(raw, expected):
    assert normalize_tag(raw) == expected


@pytest.mark.parametrize(
    "bad",
    ["", "   ", "two words", "-leading", "_leading", "slash/tag", "dot.tag", "tag!"],
)
def test_invalid_tags_rejected(bad):
    with pytest.raises(ValidationError, match="invalid tag"):
        normalize_tag(bad)


# --- normalize_tags ---

def test_normalize_tags_dedupes_and_sorts():
    assert normalize_tags(["Work", "admin", "WORK", " urgent "]) == [
        "admin",
        "urgent",
        "work",
    ]


def test_normalize_tags_empty_input():
    assert normalize_tags([]) == []


def test_normalize_tags_rejects_if_any_tag_invalid():
    with pytest.raises(ValidationError):
        normalize_tags(["good", "bad tag"])


# --- new_task ---

def test_new_task_defaults():
    task = new_task(1, "Renew passport", now=FIXED_NOW)
    assert task == Task(
        id=1,
        title="Renew passport",
        tags=[],
        path=None,
        created_at="2026-12-20T10:00:00+00:00",
        updated_at="2026-12-20T10:00:00+00:00",
        archived_at=None,
    )
    assert task.is_archived is False


def test_new_task_normalizes_tags_and_title():
    task = new_task(2, "  Pay rent ", tags=["Urgent", "admin"], now=FIXED_NOW)
    assert task.title == "Pay rent"
    assert task.tags == ["admin", "urgent"]


def test_new_task_stores_trimmed_path():
    task = new_task(3, "Scan receipts", path="  C:/docs/receipts  ", now=FIXED_NOW)
    assert task.path == "C:/docs/receipts"


def test_new_task_blank_path_rejected():
    with pytest.raises(ValidationError, match="path"):
        new_task(4, "Thing", path="   ", now=FIXED_NOW)


def test_new_task_rejects_bad_title():
    with pytest.raises(ValidationError):
        new_task(5, "   ", now=FIXED_NOW)


def test_new_task_rejects_non_positive_id():
    with pytest.raises(ValueError):
        new_task(0, "Thing", now=FIXED_NOW)


def test_new_task_converts_timestamp_to_utc():
    from datetime import timedelta

    ist = timezone(timedelta(hours=5, minutes=30))
    local = datetime(2026, 12, 20, 15, 30, 0, tzinfo=ist)
    task = new_task(6, "Thing", now=local)
    assert task.created_at == "2026-12-20T10:00:00+00:00"


def test_utc_iso_rejects_naive_datetime():
    from taskorg.models import utc_iso

    with pytest.raises(ValueError, match="timezone-aware"):
        utc_iso(datetime(2026, 12, 20, 10, 0, 0))