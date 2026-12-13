"""Manage private, source-only checkouts of public GitHub repositories."""

import errno
import hashlib
import json
import logging
import os
import re
import stat
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from django.conf import settings
from filelock import FileLock, Timeout

from .workspace import CPANEL_HOME, SLUG_RE, WORKSPACE_ROOT

logger = logging.getLogger(__name__)


GITHUB_REPOSITORY = re.compile(r"https://github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9_.-]{1,100})/?", re.ASCII | re.IGNORECASE)
GIT_BRANCH = re.compile(r"[A-Za-z0-9_.][A-Za-z0-9_./-]{0,99}", re.ASCII)


class GitSyncError(Exception):
    pass


def github_url(value):
    match = GITHUB_REPOSITORY.fullmatch(value or "")
    if not match:
        raise GitSyncError("unsupported")
    owner, name = match.groups()
    name = name.removesuffix(".git")
    if name in {"", ".", ".."}:
        raise GitSyncError("unsupported")
    return f"https://github.com/{owner}/{name}.git"


def private_source_root():
    root = Path(settings.GIT_SOURCE_ROOT).expanduser().resolve()
    public_dirs = [Path.home() / path for path in ("www", "public_html")]
    public_dirs.append(Path(WORKSPACE_ROOT))
    if settings.LOCAL_WORKSPACE_ROOT:
        public_dirs.append(Path(settings.LOCAL_WORKSPACE_ROOT).expanduser())
    if any(root.is_relative_to(path.resolve()) for path in public_dirs):
        raise GitSyncError("storage_path")
    return root


def checkout_directory(project):
    url = github_url(project.git_url)
    if not GIT_BRANCH.fullmatch(project.git_branch) or not SLUG_RE.fullmatch(project.slug):
        raise GitSyncError("unsupported")
    version = hashlib.sha256(f"{url}\n{project.git_branch}".encode()).hexdigest()[:32]
    return private_source_root() / str(project.owner_id) / project.slug / version


def _checkout_path(project, directory):
    if not settings.GIT_WORKSPACE_CHECKOUTS:
        return directory / "checkout"

    if Path.home().resolve() == Path(CPANEL_HOME).resolve():
        if not settings.GIT_PROJECT_ROOT_HTTP_PROTECTED:
            raise GitSyncError("workspace_protection")
        root = Path(WORKSPACE_ROOT).resolve()
    elif settings.LOCAL_WORKSPACE_ROOT:
        root = Path(settings.LOCAL_WORKSPACE_ROOT).expanduser().resolve()
    else:
        raise GitSyncError("workspace_missing")

    checkout = root / str(int(project.owner_id)) / project.slug
    if checkout.resolve() != checkout:
        raise GitSyncError("conflict")
    return checkout


def _has_checkout(checkout):
    metadata = checkout / ".git"
    return not checkout.is_symlink() and not metadata.is_symlink() and metadata.is_dir()


def _storage_error(error):
    if error.errno == errno.EXDEV:
        return "storage_filesystem"
    if error.errno in {errno.EACCES, errno.EPERM, errno.EROFS}:
        return "storage_permissions"
    return "unavailable"


def _sync_state(directory, checkout):
    try:
        state = json.loads((directory / "state.json").read_text())
    except (OSError, ValueError):
        return {"revision": "", "error": ""}
    if not _has_checkout(checkout):
        state["revision"] = ""
    return state


def git_sync_state(project):
    try:
        directory = checkout_directory(project)
        return _sync_state(directory, _existing_checkout(project, directory))
    except (GitSyncError, OSError) as error:
        return {"revision": "", "error": str(error) if isinstance(error, GitSyncError) else _storage_error(error)}


def _existing_checkout(project, directory):
    checkout = _checkout_path(project, directory)
    legacy = directory / "checkout"
    if checkout != legacy and not _has_checkout(checkout):
        parked = directory / "workspace-before-root"
        for previous in (parked / "source" / directory.name, checkout / "source" / directory.name, legacy):
            if previous.resolve() == previous and _has_checkout(previous):
                return previous
    return checkout


def _workspace_can_receive_checkout(checkout):
    if checkout.is_symlink():
        return False
    if not checkout.exists():
        return True
    if not checkout.is_dir():
        return False
    cgi_bin = checkout / "cgi-bin"
    entries = set(checkout.iterdir())
    return not entries or (
        entries == {cgi_bin} and not cgi_bin.is_symlink() and cgi_bin.is_dir() and not any(cgi_bin.iterdir())
    )


def _install_checkout(source, checkout):
    if not _workspace_can_receive_checkout(checkout):
        raise GitSyncError("workspace_occupied")
    cgi_bin = checkout / "cgi-bin"
    if not cgi_bin.exists():
        source.rename(checkout)
        return

    source_cgi_bin = source / cgi_bin.name
    if source_cgi_bin.exists() or source_cgi_bin.is_symlink():
        raise GitSyncError("workspace_occupied")
    mode = stat.S_IMODE(cgi_bin.stat().st_mode)
    source_cgi_bin.mkdir(mode=mode)
    try:
        # rmdir succeeds only if the cPanel directory is still empty.
        cgi_bin.rmdir()
        try:
            source.rename(checkout)
        except OSError:
            cgi_bin.mkdir(mode=mode, exist_ok=True)
            raise
    except OSError:
        source_cgi_bin.rmdir()
        raise


def _prepare_workspace(project, directory, checkout):
    checkout.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if _has_checkout(checkout):
        return

    previous = _existing_checkout(project, directory)
    parked = directory / "workspace-before-root"
    old_source = checkout / "source"
    if previous == old_source / directory.name:
        if set(checkout.iterdir()) != {old_source} or set(old_source.iterdir()) != {previous} or parked.exists():
            raise GitSyncError("workspace_occupied")
        checkout.rename(parked)
        # If interrupted here, the next sync finds the checkout in the parked workspace.
        previous = parked / "source" / directory.name
    elif not _workspace_can_receive_checkout(checkout):
        raise GitSyncError("workspace_occupied")

    if previous != checkout:
        _install_checkout(previous, checkout)


def git_sync_report(project, state=None):
    if state is None:
        state = git_sync_state(project)
    if not state["revision"]:
        return state

    try:
        checkout = _existing_checkout(project, checkout_directory(project))
        if not _has_checkout(checkout):
            return state
        home = Path.home().resolve()
    except (GitSyncError, OSError):
        return state

    if home == Path(CPANEL_HOME).resolve() and checkout.is_relative_to(Path(WORKSPACE_ROOT).resolve()):
        path = Path(WORKSPACE_ROOT) / checkout.relative_to(Path(WORKSPACE_ROOT).resolve())
        return {**state, "checkout": str(path)}
    path = f"~/{checkout.relative_to(home).as_posix()}" if checkout.is_relative_to(home) else str(checkout)
    return {**state, "checkout": path}


def _git(*args, cwd):
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "TMP", "TEMP", "TMPDIR") if key in os.environ}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="https",
    )
    try:
        return subprocess.run(
            ["git", "-c", f"core.hooksPath={os.devnull}", "-c", "http.followRedirects=false",
             "-c", "credential.helper=", "-c", "maintenance.auto=false", *args],
            cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
            check=True, timeout=25,
        ).stdout.strip()
    except subprocess.TimeoutExpired as exc:
        raise GitSyncError("timeout") from exc
    except FileNotFoundError as exc:
        raise GitSyncError("git_start_failed") from exc
    except OSError as exc:
        raise GitSyncError(_storage_error(exc)) from exc
    except subprocess.CalledProcessError as exc:
        raise GitSyncError("failed") from exc


def _update_checkout(project, directory, checkout):
    url = github_url(project.git_url)
    if checkout.is_symlink():
        raise GitSyncError("conflict")
    if not _has_checkout(checkout):
        if not _workspace_can_receive_checkout(checkout):
            raise GitSyncError("workspace_occupied")
        with TemporaryDirectory(prefix="clone-", dir=directory) as staging:
            source = Path(staging) / "checkout"
            _git("clone", "--depth", "1", "--single-branch", "--no-tags", "--no-recurse-submodules",
                 "--branch", project.git_branch, "--", url, str(source), cwd=directory)
            revision = _git("rev-parse", "HEAD", cwd=source)
            _install_checkout(source, checkout)
            return revision

    if (
        _git("config", "--local", "--get", "remote.origin.url", cwd=checkout) != url
        or _git("symbolic-ref", "--quiet", "--short", "HEAD", cwd=checkout) != project.git_branch
        or _git("status", "--porcelain", "--untracked-files=no", cwd=checkout)
    ):
        raise GitSyncError("conflict")
    _git("fetch", "--no-tags", "--no-recurse-submodules", "--", url,
         f"refs/heads/{project.git_branch}", cwd=checkout)
    current = _git("rev-parse", "HEAD", cwd=checkout)
    remote = _git("rev-parse", "FETCH_HEAD", cwd=checkout)
    if current != remote:
        try:
            _git("merge-base", "--is-ancestor", current, remote, cwd=checkout)
        except GitSyncError as exc:
            if str(exc) == "failed":
                raise GitSyncError("conflict") from exc
            raise
        try:
            _git("merge", "--ff-only", "--no-overwrite-ignore", remote, cwd=checkout)
        except GitSyncError as exc:
            if str(exc) == "failed":
                raise GitSyncError("conflict") from exc
            raise
    return remote


def sync_git_source(project):
    try:
        directory = checkout_directory(project)
        checkout = _checkout_path(project, directory)
        private_source_root().mkdir(mode=0o700, parents=True, exist_ok=True)
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock_directory = directory.parent if settings.GIT_WORKSPACE_CHECKOUTS else directory
        with FileLock(lock_directory / "sync.lock", timeout=0):
            state = _sync_state(directory, _existing_checkout(project, directory))
            try:
                if settings.GIT_WORKSPACE_CHECKOUTS:
                    _prepare_workspace(project, directory, checkout)
                state = {"revision": _update_checkout(project, directory, checkout), "error": ""}
            except (GitSyncError, OSError) as exc:
                state["error"] = str(exc) if isinstance(exc, GitSyncError) else _storage_error(exc)
                if isinstance(exc, OSError):
                    logger.warning("Git workspace update failed for project %s: %s", project.slug, exc)
            temp = directory / "state.tmp"
            temp.write_text(json.dumps(state))
            temp.replace(directory / "state.json")
            return state
    except Timeout:
        return {**git_sync_state(project), "error": "busy"}
    except GitSyncError as exc:
        return {"revision": "", "error": str(exc)}
    except OSError as exc:
        logger.warning("Git state storage failed for project %s: %s", project.slug, exc)
        return {**git_sync_state(project), "error": _storage_error(exc)}
