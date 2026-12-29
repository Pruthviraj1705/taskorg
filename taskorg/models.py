"""Domain model: the Task record, validation, and tag normalization.

No file I/O and no printing happen here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable

from .errors import ValidationError

MAX_TITLE_LENGTH = 200
_TAG_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]*")


@dataclass
class Task:
    id: int
    title: str
    tags: list[str] = field(default_factory=list)
    path: str | None = None
    created_at: str = ""
    updated_at: str = ""
    archived_at: str | None = None

    @property
    def is_archived(self) -> bool:
        return self.archived_at is not None


def validate_title(raw: str) -> str:
    """Trim the title and check its length. Returns the cleaned title."""
    title = raw.strip()
    if not title:
        raise ValidationError("title cannot be empty")
    if len(title) > MAX_TITLE_LENGTH:
        raise ValidationError(f"title must be {MAX_TITLE_LENGTH} characters or fewer")
    return title


def normalize_tag(raw: str) -> str:
    """Lowercase and trim a tag. Reject anything outside a-z, 0-9, '-', '_'."""
    tag = raw.strip().lower()
    if not _TAG_PATTERN.fullmatch(tag):
        raise ValidationError(
            f"invalid tag {raw!r}: use letters, digits, '-' or '_' (no spaces)"
        )
    return tag


def normalize_tags(raw_tags: Iterable[str]) -> list[str]:
    """Normalize, de-duplicate, and sort a collection of tags."""
    return sorted({normalize_tag(t) for t in raw_tags})


def utc_iso(now: datetime) -> str:
    """Format an aware datetime as ISO 8601 in UTC."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    return now.astimezone(timezone.utc).isoformat(timespec="seconds")


def new_task(
    task_id: int,
    title: str,
    tags: Iterable[str] = (),
    path: str | None = None,
    now: datetime | None = None,
) -> Task:
    """Build a validated, active Task with timestamps set to `now` (UTC)."""
    if task_id < 1:
        raise ValueError("task_id must be a positive integer")

    clean_path = None
    if path is not None:
        clean_path = path.strip()
        if not clean_path:
            raise ValidationError("path cannot be empty; omit it instead")

    timestamp = utc_iso(now or datetime.now(timezone.utc))
    return Task(
        id=task_id,
        title=validate_title(title),
        tags=normalize_tags(tags),
        path=clean_path,
        created_at=timestamp,
        updated_at=timestamp,
        archived_at=None,
    )