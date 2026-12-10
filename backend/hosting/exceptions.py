class CPanelError(Exception):
    """Base error for everything that goes wrong talking to cPanel."""


class CPanelAuthError(CPanelError):
    """Bad credentials, or the session/security token expired."""


class CPanelTimeout(CPanelError):
    """The server did not answer in time (the action may still be running)."""


class CPanelValidationError(CPanelError):
    """Input rejected locally, before anything was sent to the server."""


class ResourceAlreadyExists(CPanelError):
    """Domain, database or user already exists. Nothing was changed."""


class ResourceNotFound(CPanelError):
    """Domain, database or user does not exist. Nothing was changed."""


class CPanelConflict(CPanelError):
    """The resource changed underneath us (e.g. DNS zone serial mismatch). Retry."""
