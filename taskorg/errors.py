"""Error types. The CLI maps these to exit codes."""


class TaskOrgError(Exception):
    """Base class for all expected taskorg errors."""


class ValidationError(TaskOrgError):
    """User input is invalid. CLI exit code 2."""


class NotFoundError(TaskOrgError):
    """A referenced task does not exist. CLI exit code 1."""


class StoreError(TaskOrgError):
    """The store file is unreadable, corrupt, or cannot be written. CLI exit code 1."""