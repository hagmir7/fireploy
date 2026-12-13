from pathlib import Path

from django.conf import settings

from .services.workspace import SLUG_RE


class WorkspaceError(Exception):
    pass


def users_root() -> Path:
    root = getattr(settings, "LOCAL_WORKSPACE_ROOT", "")
    if not root:
        raise WorkspaceError("LOCAL_WORKSPACE_ROOT is not configured.")
    return Path(root)


def project_local_path(owner_id, slug) -> Path:
    if not SLUG_RE.fullmatch(slug or ""):
        raise WorkspaceError("Invalid project slug.")
    return users_root() / str(int(owner_id)) / slug
