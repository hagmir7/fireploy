"""Manage private, source-only checkouts of public GitHub repositories."""

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from django.conf import settings
from filelock import FileLock, Timeout

from .workspace import CPANEL_HOME, SLUG_RE, WORKSPACE_ROOT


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
        raise GitSyncError("unavailable")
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
        root = Path(WORKSPACE_ROOT).resolve()
    elif settings.LOCAL_WORKSPACE_ROOT:
        root = Path(settings.LOCAL_WORKSPACE_ROOT).expanduser().resolve()
    else:
        raise GitSyncError("unavailable")

    parent = root / str(int(project.owner_id)) / project.slug / "source"
    if parent.resolve() != parent:
        raise GitSyncError("conflict")
    return parent / directory.name


def _has_checkout(checkout):
    metadata = checkout / ".git"
    return not checkout.is_symlink() and not metadata.is_symlink() and metadata.is_dir()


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
        return {"revision": "", "error": str(error) if isinstance(error, GitSyncError) else "unavailable"}


def _existing_checkout(project, directory):
    checkout = _checkout_path(project, directory)
    legacy = directory / "checkout"
    if settings.GIT_WORKSPACE_CHECKOUTS and not checkout.exists() and not checkout.is_symlink():
        return legacy
    return checkout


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
    except OSError as exc:
        raise GitSyncError("unavailable") from exc
    except subprocess.CalledProcessError as exc:
        raise GitSyncError("failed") from exc


def _update_checkout(project, directory, checkout):
    url = github_url(project.git_url)
    if checkout.is_symlink():
        raise GitSyncError("conflict")
    if not checkout.exists():
        with TemporaryDirectory(prefix="clone-", dir=directory) as staging:
            source = Path(staging) / "checkout"
            _git("clone", "--depth", "1", "--single-branch", "--no-tags", "--no-recurse-submodules",
                 "--branch", project.git_branch, "--", url, str(source), cwd=directory)
            revision = _git("rev-parse", "HEAD", cwd=source)
            source.rename(checkout)
            return revision

    if not _has_checkout(checkout):
        raise GitSyncError("conflict")
    if (
        _git("symbolic-ref", "--quiet", "--short", "HEAD", cwd=checkout) != project.git_branch
        or _git("status", "--porcelain", cwd=checkout)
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
        _git("merge", "--ff-only", remote, cwd=checkout)
    return remote


def sync_git_source(project):
    try:
        directory = checkout_directory(project)
        checkout = _checkout_path(project, directory)
        private_source_root().mkdir(mode=0o700, parents=True, exist_ok=True)
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with FileLock(directory / "sync.lock", timeout=0):
            legacy = directory / "checkout"
            if checkout != legacy and not checkout.exists() and not checkout.is_symlink():
                checkout.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                if _has_checkout(legacy):
                    legacy.rename(checkout)
            state = _sync_state(directory, checkout)
            try:
                state = {"revision": _update_checkout(project, directory, checkout), "error": ""}
            except GitSyncError as exc:
                state["error"] = str(exc)
            temp = directory / "state.tmp"
            temp.write_text(json.dumps(state))
            temp.replace(directory / "state.json")
            return state
    except Timeout:
        return {**git_sync_state(project), "error": "busy"}
    except GitSyncError as exc:
        return {"revision": "", "error": str(exc)}
    except OSError:
        return {"revision": "", "error": "unavailable"}
