"""Run operator-approved deployment jobs outside the web process."""

import hashlib
import logging
import os
import re
import shutil
import signal
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import requests
from django.conf import settings
from filelock import FileLock, Timeout

from .models import Deployment, Domain, Project
from .services.git_source import GitSyncError, _git, private_source_root
from .services.project_domains import configure_default_domain, platform_domain
from .services.workspace import CPANEL_HOME, SLUG_RE, WORKSPACE_ROOT

logger = logging.getLogger(__name__)

STEP_TIMEOUT = 600
MAX_LOG_CHARS = 200_000
SAFE_ENV_KEYS = ("PATH", "SYSTEMROOT", "LANG", "LC_ALL")
COMMAND_GROUPS = ("install_commands", "build_commands", "post_deploy_commands")


class DeployError(Exception):
    pass


def _log(deployment, text):
    deployment.logs = (deployment.logs + text.rstrip() + "\n")[-MAX_LOG_CHARS:]
    deployment.save(update_fields=["logs"])


def _run(deployment, args, cwd, env, label):
    _log(deployment, f"Running {label}")
    with tempfile.TemporaryFile() as output:
        with subprocess.Popen(
            args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=output, stderr=subprocess.STDOUT, start_new_session=True,
        ) as process:
            try:
                code = process.wait(timeout=STEP_TIMEOUT)
            except subprocess.TimeoutExpired as exc:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                raise DeployError(f"Timed out during {label}.") from exc
            finally:
                output.seek(max(0, output.tell() - 20_000))
                result = output.read().decode(errors="replace").strip()
                if result:
                    _log(deployment, result)
    if code != 0:
        raise DeployError(f"{label} exited with status {code}.")
    return result


def _workspace(project):
    if not SLUG_RE.fullmatch(project.slug):
        raise DeployError("The project workspace identifier is invalid.")
    if Path.home().resolve() == Path(CPANEL_HOME).resolve():
        if not settings.GIT_PROJECT_ROOT_HTTP_PROTECTED:
            raise DeployError("Confirm cPanel HTTP protection for the project workspace before deploying.")
        root = Path(WORKSPACE_ROOT).resolve()
    elif settings.LOCAL_WORKSPACE_ROOT:
        root = Path(settings.LOCAL_WORKSPACE_ROOT).expanduser().resolve()
    else:
        raise DeployError("Configure a local deployment workspace on the worker.")
    path = root / str(project.owner_id) / project.slug
    if path.resolve() != path or not path.is_dir():
        raise DeployError("The provisioned project directory is missing or is a symbolic link.")
    return path


def _relative(value):
    if not isinstance(value, str) or "\\" in value or ":" in value:
        raise DeployError("The deployment contains an invalid relative path.")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or ".git" in path.parts:
        raise DeployError("The deployment contains an invalid relative path.")
    return path


def _inside(root, relative):
    path = root.joinpath(*relative.parts)
    if not path.resolve().is_relative_to(root):
        raise DeployError(f"{relative} points outside the checkout.")
    return path


def _git_revision(root, approved):
    metadata = root / ".git"
    if not metadata.is_dir() or metadata.is_symlink():
        raise DeployError("Clone the repository into the project workspace before deploying.")
    if _git("rev-parse", "HEAD", cwd=root) != approved:
        raise DeployError("The workspace Git revision differs from the approved deployment source.")
    if _git("status", "--porcelain", "--untracked-files=no", cwd=root):
        raise DeployError("The Git workspace contains edits to tracked files.")
    return approved


def _extract_zip(project, root, approved):
    if not project.source_archive:
        raise DeployError("The project has no source archive.")
    with project.source_archive.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != approved:
            raise DeployError("The source archive differs from the approved deployment source.")
        source.seek(0)
        with zipfile.ZipFile(source) as archive:
            entries = archive.infolist()
            if sum(entry.file_size for entry in entries) > settings.WORKSPACE_MAX_MB * 1024 * 1024:
                raise DeployError("Archive is too large once extracted.")
            for entry in entries:
                _relative(entry.filename)
            archive.extractall(root)
    children = list(root.iterdir())
    if len(children) == 1 and children[0].is_dir():
        wrapped = children[0].rename(root.parent / "unwrapped")
        for item in wrapped.iterdir():
            item.rename(root / item.name)


def _run_steps(deployment, root, scratch):
    cfg = deployment.config_snapshot
    public_root = _relative(cfg.get("document_root") or ".")
    entry_point = _relative(cfg["entry_point"]) if cfg.get("entry_point") else None
    missing = [path for path in cfg.get("required_files", []) if not _inside(root, _relative(path)).is_file()]
    if missing:
        raise DeployError(f"Missing required files: {', '.join(missing)}")

    env = {key: os.environ[key] for key in SAFE_ENV_KEYS if key in os.environ}
    env.update(cfg.get("env_defaults") or {})
    env.update(HOME=str(scratch), TMPDIR=str(scratch))
    runtime = cfg.get("runtime_version")
    if runtime:
        technology = deployment.project.technology.name.casefold()
        if any(name in technology for name in ("php", "laravel", "wordpress")):
            args = ["php", "-r", "echo PHP_VERSION;"]
        elif any(name in technology for name in ("node", "javascript", "react", "vue", "next")):
            args = ["node", "--version"]
        elif any(name in technology for name in ("python", "django", "flask")):
            args = ["python3", "--version"]
        else:
            raise DeployError("The worker cannot verify the configured runtime for this technology.")
        installed = _run(deployment, args, root, env, "runtime version check")
        if not re.search(rf"(?<![0-9.])v?{re.escape(runtime)}(?:\.|$)", installed):
            raise DeployError(f"The worker does not have the template's required runtime {runtime}.")

    for group in COMMAND_GROUPS:
        commands = cfg.get(group, [])
        for index, command in enumerate(commands, 1):
            label = f"{group.removesuffix('_commands').replace('_', ' ')} step {index}/{len(commands)}"
            _run(deployment, ["bash", "-e", "-o", "pipefail", "-c", command], root, env, label)

    if not _inside(root, public_root).is_dir():
        raise DeployError(f"Document root does not exist: {public_root}")
    if entry_point and not _inside(root, entry_point).is_file():
        raise DeployError(f"Entry point does not exist: {entry_point}")


def _preserve_zip_data(root, staged, paths):
    for name in paths:
        relative = _relative(name)
        if not relative.parts:
            raise DeployError("A writable path must identify a file or directory below the workspace.")
        existing = _inside(root, relative)
        if existing.exists():
            target = _inside(staged, relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            if existing.is_dir():
                shutil.copytree(existing, target, dirs_exist_ok=True, symlinks=True)
            else:
                shutil.copy2(existing, target)


def _publish_zip(deployment, root, staged, backup):
    prior_release = deployment.project.deployments.filter(
        status=Deployment.Status.SUCCESS,
    ).exclude(pk=deployment.pk).exists()
    if (root / ".git").exists() or (not prior_release and any(item.name != "cgi-bin" for item in root.iterdir())):
        raise DeployError("The destination contains an existing checkout or unmanaged project files.")
    root.rename(backup)
    try:
        staged.rename(root)
    except OSError:
        backup.rename(root)
        raise
    _log(deployment, f"Published to {deployment.project.workspace_rel}. Previous files saved by the worker.")


def _health_check(deployment):
    path = deployment.config_snapshot.get("health_check_path")
    if not path:
        return
    parsed = urlsplit(path)
    domain = deployment.project.domain
    suffix = platform_domain()
    if (
        not path.startswith("/") or path.startswith("//") or parsed.netloc or parsed.scheme or parsed.fragment
        or not suffix or not domain.endswith(f".{suffix}")
        or not re.fullmatch(r"[a-z0-9-]+", domain.removesuffix(f".{suffix}"))
    ):
        raise DeployError("The health check needs a local path and a configured default project domain.")
    with requests.get(f"https://{domain}{path}", timeout=10, allow_redirects=False, stream=True) as response:
        if not 200 <= response.status_code < 300:
            raise DeployError(f"Health check returned HTTP {response.status_code}.")
    _log(deployment, "Health check passed.")


def _execute(deployment, state_root):
    project = deployment.project
    approved = settings.DEPLOY_TRUSTED_SOURCES.get(str(project.uuid), "")
    length = 40 if project.source_type == Project.Source.GIT else 64
    if not isinstance(approved, str) or not re.fullmatch(rf"[0-9a-f]{{{length}}}", approved):
        raise DeployError("No approved source revision is configured for this project on the deployment worker.")

    root = _workspace(project)
    with tempfile.TemporaryDirectory(prefix="deployment-", dir=state_root) as directory:
        scratch = Path(directory)
        if project.source_type == Project.Source.GIT:
            deployment.source_ref = _git_revision(root, approved)
            deployment.save(update_fields=["source_ref"])
            _run_steps(deployment, root, scratch)
            _log(deployment, f"Deployment commands completed in {project.workspace_rel}.")
        else:
            staged = scratch / "source"
            staged.mkdir()
            _extract_zip(project, staged, approved)
            _preserve_zip_data(root, staged, [".env", "cgi-bin", *deployment.config_snapshot.get("writable_paths", [])])
            deployment.source_ref = approved
            deployment.save(update_fields=["source_ref"])
            _run_steps(deployment, staged, scratch)
            _publish_zip(deployment, root, staged, state_root / f"deployment-{deployment.pk}-previous")
    if project.domain:
        domain = project.domains.filter(name=project.domain, kind=Domain.Kind.SUBDOMAIN, parent__isnull=True).first()
        if domain:
            configure_default_domain(domain.pk, public_root=deployment.config_snapshot.get("document_root") or ".")
            domain.refresh_from_db(fields=["status"])
            if domain.status != Domain.Status.ACTIVE:
                raise DeployError("The build completed, but cPanel could not apply the template document root. Check the default domain in the project overview.")
            _log(deployment, "Verified the default domain document root.")
    _health_check(deployment)


def run_deployment(deployment):
    project = deployment.project
    if not SLUG_RE.fullmatch(project.slug):
        return False
    lock_root = private_source_root() / str(project.owner_id) / project.slug
    lock_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with FileLock(lock_root / "sync.lock", timeout=0):
            deployment.refresh_from_db(fields=["status", "logs", "source_ref"])
            if deployment.status == Deployment.Status.RUNNING:
                _log(deployment, "The previous worker stopped. Queue a new deployment to retry.")
                deployment.status = Deployment.Status.FAILED
                deployment.save(update_fields=["status"])
                return True
            if deployment.status != Deployment.Status.PENDING:
                return False
            deployment.status = Deployment.Status.RUNNING
            deployment.save(update_fields=["status"])
            _log(deployment, "Deployment worker started.")
            try:
                _execute(deployment, lock_root)
            except (DeployError, GitSyncError, OSError, ValueError, zipfile.BadZipFile, requests.RequestException) as error:
                _log(deployment, f"ERROR: {error}")
                deployment.status = Deployment.Status.FAILED
            except Exception:
                logger.exception("Deployment %s crashed", deployment.pk)
                _log(deployment, "ERROR: unexpected deployment failure.")
                deployment.status = Deployment.Status.FAILED
            else:
                deployment.status = Deployment.Status.SUCCESS
                Project.objects.filter(pk=project.pk).update(status=Project.Status.ACTIVE)
            deployment.save(update_fields=["status"])
            return True
    except Timeout:
        return False
