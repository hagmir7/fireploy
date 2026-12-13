import logging
import re
from pathlib import Path, PurePosixPath

from django.conf import settings

from ..exceptions import CPanelError
from .client import CPanelClient

logger = logging.getLogger(__name__)

CPANEL_HOME = PurePosixPath("/home/sc4agha6919")
WORKSPACE_ROOT = CPANEL_HOME / "www" / "users"
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


class WorkspaceProvisioningError(Exception):
    pass


def user_rel(user_id) -> str:
    """Home-relative path, as cPanel's addon/subdomain APIs expect: www/users/3"""
    return str((WORKSPACE_ROOT / str(int(user_id))).relative_to(CPANEL_HOME))


def project_rel(user_id, slug) -> str:
    return f"{user_rel(user_id)}/{slug}"


def provision_workspace(user_id: int, slug: str | None = None) -> list[str]:
    """Create users/<id>/ (and users/<id>/<slug>/ when given), locally and on cPanel."""
    user_id = int(user_id)
    if slug is not None and not SLUG_RE.match(slug):
        raise WorkspaceProvisioningError("Invalid project slug.")
    parts = [str(user_id)] + ([slug] if slug else [])
    locations = []
    failures = []

    local_root = getattr(settings, "LOCAL_WORKSPACE_ROOT", "")
    if local_root:
        local_path = Path(local_root).joinpath(*parts)
        try:
            local_path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            logger.error("Local workspace %s: %s", local_path, exc)
            failures.append(f"Local workspace at {local_path}: {exc.strerror}.")
        else:
            locations.append(f"{local_path} (local)")

    if settings.CPANEL_USERNAME or settings.CPANEL_PASSWORD:
        try:
            provision_cpanel_workspace(user_id, slug)
        except CPanelError as exc:
            logger.error("cPanel workspace failed: %s", exc)
            failures.append("cPanel workspace failed. Check credentials and File Manager access.")
        else:
            locations.append(f"{WORKSPACE_ROOT.joinpath(*parts)} (cPanel)")

    if failures:
        raise WorkspaceProvisioningError(" ".join(failures))
    return locations


def provision_cpanel_workspace(user_id: int, slug: str | None = None) -> None:
    if settings.CPANEL_USERNAME != CPANEL_HOME.name or not settings.CPANEL_PASSWORD:
        raise CPanelError("Configure cPanel credentials for the workspace account.")

    with CPanelClient(settings.CPANEL_USERNAME, settings.CPANEL_PASSWORD) as client:
        user_dir = WORKSPACE_ROOT / str(int(user_id))
        ensure_directory(client, WORKSPACE_ROOT)
        ensure_directory(client, user_dir)
        if slug:
            ensure_directory(client, user_dir / slug)


def ensure_directory(client: CPanelClient, directory: PurePosixPath) -> None:
    parent = str(directory.parent)
    response = client.api2(
        "Fileman", "mkdir", timeout=(5, 10), path=parent, name=directory.name,
        permissions="0755",
    )
    if any(
        row.get("name") == directory.name
        and not row.get("reason")
        and row.get("result", 1) in (1, "1")
        for row in fileman_rows(response)
    ):
        return

    # A previous or concurrent attempt may already have created the directory.
    response = client.api2(
        "Fileman", "listfiles", timeout=(5, 10), dir=parent, types="dir",
    )
    if not any(
        row.get("file") == directory.name and row.get("type") == "dir"
        for row in fileman_rows(response)
    ):
        raise CPanelError(f"Could not create workspace directory {directory}.")


def fileman_rows(response):
    result = response.get("cpanelresult") if isinstance(response, dict) else None
    if not isinstance(result, dict) or result.get("error"):
        return []
    event = result.get("event")
    rows = result.get("data")
    if not isinstance(event, dict) or event.get("result") not in (1, "1"):
        return []
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []