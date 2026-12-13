"""Run operator-approved deployment jobs outside the web process."""

import hashlib
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import zipfile
from datetime import timedelta
from pathlib import Path, PurePosixPath
from threading import Thread
from urllib.parse import quote, urlsplit

import requests
from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone
from filelock import FileLock, Timeout

from .database_credentials import connection_environment, dotenv_value, write_database_environment
from .models import Deployment, Domain, Project, UserDatabase
from .services.git_source import GitSyncError, _git, github_url, private_source_root
from .services.project_domains import configure_default_domain, platform_domain
from .services.workspace import CPANEL_HOME, SLUG_RE, WORKSPACE_ROOT

logger = logging.getLogger(__name__)

STEP_TIMEOUT = 600
MAX_LOG_CHARS = 200_000
STARTUP_GRACE = timedelta(seconds=30)
SAFE_ENV_KEYS = ("PATH", "SYSTEMROOT", "LANG", "LC_ALL")
COMMAND_GROUPS = ("install_commands", "build_commands", "post_deploy_commands")


class DeployError(Exception):
    pass


class DeploymentInProgress(Exception):
    pass


def _log(deployment, text):
    existing = deployment.logs
    if existing and not existing.endswith("\n"):
        existing += "\n"
    deployment.logs = (existing + text.rstrip() + "\n")[-MAX_LOG_CHARS:]
    deployment.save(update_fields=["logs"])


def _run(deployment, args, cwd, env, label, redactions=()):
    _log(deployment, f"Running {label}")
    with tempfile.NamedTemporaryFile() as output, open(output.name, "rb") as reader:
        with subprocess.Popen(
            args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=output, stderr=subprocess.STDOUT, start_new_session=True,
        ) as process:
            for _ in range(STEP_TIMEOUT):
                try:
                    code = process.wait(timeout=1)
                    break
                except subprocess.TimeoutExpired:
                    _read_output(deployment, reader, redactions)
            else:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                _read_output(deployment, reader, redactions, final=True)
                raise DeployError(f"Timed out during {label}.")
            _read_output(deployment, reader, redactions, final=True)
            reader.seek(max(0, reader.seek(0, os.SEEK_END) - 20_000))
            result = reader.read().decode(errors="replace").strip()
    if code != 0:
        raise DeployError(f"{label} exited with status {code}.")
    return result


def _read_output(deployment, reader, redactions=(), final=False):
    position = reader.tell()
    end = reader.seek(0, os.SEEK_END)
    start = max(position, end - 20_000)
    reader.seek(start)
    data = reader.read(20_000)
    if redactions:
        # Work on complete lines so a password split between polls stays private.
        boundary = len(data) if final else data.rfind(b"\n") + 1
        reader.seek(start + boundary)
        data = data[:boundary]
        if start > position:
            data = data.partition(b"\n")[2]
        for secret in redactions:
            data = data.replace(secret, b"[redacted]")
    text = data.decode(errors="replace")
    if text:
        deployment.logs = (deployment.logs + text)[-MAX_LOG_CHARS:]
        deployment.save(update_fields=["logs"])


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


def _git_revision(root, approved=None):
    metadata = root / ".git"
    if not metadata.is_dir() or metadata.is_symlink():
        raise DeployError("Clone the repository into the project workspace before deploying.")
    revision = _git("rev-parse", "HEAD", cwd=root)
    if approved is not None and revision != approved:
        raise DeployError("The workspace Git revision differs from the approved deployment source.")
    if _git("status", "--porcelain", "--untracked-files=no", cwd=root):
        raise DeployError("The Git workspace contains edits to tracked files.")
    return revision


def _extract_zip(project, root, approved, config):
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
    configured_paths = [config.get("document_root"), config.get("entry_point"), *config.get("required_files", [])]
    expected_roots = {path.parts[0] for name in configured_paths if name and (path := _relative(name)).parts}
    if len(children) == 1 and children[0].is_dir() and children[0].name not in expected_roots:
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
    database_id = cfg.get("database_id", deployment.project.database_id)
    database = UserDatabase.objects.filter(pk=database_id, owner=deployment.project.owner_id).first() if database_id else None
    if database is None and (database_id or cfg.get("requires_database")):
        raise DeployError("Select an owned database in Project Settings before deploying this template.")
    if database and _inside(root, public_root) == root.resolve():
        raise DeployError("Set the template document root to a public subdirectory before deploying with a database.")
    values = connection_environment(database) if database else {}
    env.update(values)
    password = values.get("DB_PASSWORD")
    redactions = ()
    if password:
        variants = {password, dotenv_value(password)[1:-1], quote(password, safe="")}
        redactions = tuple(item.encode() for item in sorted(variants, key=len, reverse=True))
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
        installed = _run(deployment, args, root, env, "runtime version check", redactions)
        if not re.search(rf"(?<![0-9.])v?{re.escape(runtime)}(?:\.|$)", installed):
            raise DeployError(f"The worker does not have the template's required runtime {runtime}.")

    if values:
        write_database_environment(root, values)
        if (root / "artisan").is_file():
            _inside(root, PurePosixPath("bootstrap/cache/config.php")).unlink(missing_ok=True)

    for group in COMMAND_GROUPS:
        commands = cfg.get(group, [])
        for index, command in enumerate(commands, 1):
            label = f"{group.removesuffix('_commands').replace('_', ' ')} step {index}/{len(commands)}"
            _run(deployment, ["bash", "-e", "-o", "pipefail", "-c", command], root, env, label, redactions)

    if values:
        write_database_environment(root, values)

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


def _approved_source(project):
    approved = project.approved_deployment_source or settings.DEPLOY_TRUSTED_SOURCES.get(str(project.uuid), "")
    length = 40 if project.source_type == Project.Source.GIT else 64
    if not isinstance(approved, str) or not re.fullmatch(rf"[0-9a-f]{{{length}}}", approved):
        raise DeployError("No approved source revision is configured for this project. Staff can approve it from the Deployments tab.")
    return approved


def _execute(deployment, state_root):
    project = deployment.project
    approved = _approved_source(project)
    if deployment.source_ref and deployment.source_ref != approved:
        raise DeployError("The deployment source approval changed. Start a new deployment.")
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
            _extract_zip(project, staged, approved, deployment.config_snapshot)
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


def _lock_root(project):
    if not SLUG_RE.fullmatch(project.slug):
        raise DeployError("The project workspace identifier is invalid.")
    lock_root = private_source_root() / str(project.owner_id) / project.slug
    lock_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return lock_root


def review_deployment_source(project, expected_revision=None):
    try:
        lock_root = _lock_root(project)
        with FileLock(lock_root / "sync.lock", timeout=0):
            project.refresh_from_db(fields=["source_type", "source_archive", "git_url", "git_branch", "approved_deployment_source"])
            source = {}
            if project.source_type == Project.Source.GIT:
                root = _workspace(project)
                revision = _git_revision(root)
                repository = github_url(_git("config", "--local", "--get", "remote.origin.url", cwd=root))
                branch = _git("symbolic-ref", "--quiet", "--short", "HEAD", cwd=root)
                if repository.casefold() != github_url(project.git_url).casefold() or branch != project.git_branch:
                    raise DeployError("The workspace repository or branch differs from the project settings.")
                source["commit_url"] = f"{repository.removesuffix('.git')}/commit/{revision}"
            else:
                if not project.source_archive:
                    raise DeployError("The project has no source archive.")
                with project.source_archive.open("rb") as archive:
                    revision = hashlib.file_digest(archive, "sha256").hexdigest()
            if expected_revision is not None:
                if revision != expected_revision:
                    raise DeployError("The source changed after you opened the review. Review the new revision before approving.")
                project.approved_deployment_source = revision
                project.save(update_fields=["approved_deployment_source"])
            return {
                **source,
                "revision": revision,
                "approved": revision == (
                    project.approved_deployment_source or settings.DEPLOY_TRUSTED_SOURCES.get(str(project.uuid))
                ),
            }
    except Timeout as error:
        raise DeploymentInProgress("Wait for the current project operation to finish before reviewing its source.") from error
    except (OSError, GitSyncError) as error:
        raise DeployError("The current deployment source could not be read.") from error


def _fail_running(pk, message):
    deployment = Deployment.objects.filter(pk=pk, status=Deployment.Status.RUNNING).first()
    if deployment:
        logs = (deployment.logs + f"ERROR: {message}\n")[-MAX_LOG_CHARS:]
        Deployment.objects.filter(pk=pk, status=Deployment.Status.RUNNING).update(status=Deployment.Status.FAILED, logs=logs)


def _watch_process(process, pk, diagnostics):
    try:
        code = process.wait()
        if code:
            diagnostics.seek(max(0, diagnostics.seek(0, os.SEEK_END) - 4000))
            logger.warning("Deployment process %s exited with status %s: %s", pk, code, diagnostics.read().decode(errors="replace"))
        _fail_running(pk, "The deployment process stopped before it recorded a result.")
    finally:
        diagnostics.close()
        close_old_connections()


def reconcile_deployments(project):
    stale = project.deployments.filter(status=Deployment.Status.RUNNING, date__lt=timezone.now() - STARTUP_GRACE)
    if not stale.exists():
        return
    try:
        lock_root = _lock_root(project)
        with FileLock(lock_root / "sync.lock", timeout=0):
            for pk in stale.values_list("pk", flat=True):
                _fail_running(pk, "The deployment process stopped before it recorded a result.")
    except (Timeout, OSError, GitSyncError, DeployError):
        return


def start_deployment(project):
    snapshot = project.template.deploy_config.snapshot()
    snapshot["database_id"] = project.database_id
    try:
        approved = _approved_source(project)
        _workspace(project)
        lock_root = _lock_root(project)
    except (DeployError, GitSyncError, OSError) as error:
        return Deployment.objects.create(
            project=project, config_snapshot=snapshot, status=Deployment.Status.FAILED, logs=f"ERROR: {error}\n",
        )

    try:
        with FileLock(lock_root / "launch.lock", timeout=0):
            reconcile_deployments(project)
            if project.deployments.filter(status=Deployment.Status.RUNNING).exists():
                raise DeploymentInProgress("A deployment is already running for this project.")
            project.deployments.filter(status=Deployment.Status.PENDING).update(
                status=Deployment.Status.FAILED, logs="Superseded by a directly started deployment.\n",
            )
            deployment = Deployment.objects.create(
                project=project, config_snapshot=snapshot, source_ref=approved,
                status=Deployment.Status.RUNNING, logs="Starting deployment process.\n",
            )
            diagnostics = None
            try:
                diagnostics = tempfile.TemporaryFile()
                process = subprocess.Popen(
                    [sys.executable, str(settings.BASE_DIR / "manage.py"), "run_deployment", str(deployment.pk)],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=diagnostics, start_new_session=True,
                )
            except OSError:
                if diagnostics is not None:
                    diagnostics.close()
                logger.exception("Could not start deployment %s", deployment.pk)
                _fail_running(deployment.pk, "The web server could not launch the deployment process.")
                deployment.refresh_from_db()
            else:
                Thread(target=_watch_process, args=(process, deployment.pk, diagnostics), daemon=True).start()
            return deployment
    except Timeout as error:
        raise DeploymentInProgress("A deployment is already starting for this project.") from error


def run_deployment(deployment):
    project = deployment.project
    lock_root = _lock_root(project)
    try:
        with FileLock(lock_root / "sync.lock", timeout=0):
            deployment.refresh_from_db(fields=["status", "logs", "source_ref"])
            if deployment.status != Deployment.Status.RUNNING:
                return False
            _log(deployment, "Deployment process started.")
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
        _fail_running(deployment.pk, "The project workspace is busy. Try again after the current operation finishes.")
        return False
