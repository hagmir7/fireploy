import logging
import os
import shlex
import subprocess
import tempfile
import zipfile
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from . import workspace
from .domain_config import render_htaccess, write_htaccess
from .models import Deployment, DomainConfig, Project

logger = logging.getLogger(__name__)

STEP_TIMEOUT = 600
MAX_LOG_CHARS = 200_000
STALE_AFTER = timedelta(hours=1)  # a "running" deployment older than this is considered dead

# Only these variables reach tenant-controlled commands (never the Django secrets).
SAFE_ENV_KEYS = (
    "PATH", "HOME", "USERPROFILE", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL",
)

class DeployError(Exception):
    pass


def _clean_env(extra=None) -> dict:
    env = {k: os.environ[k] for k in SAFE_ENV_KEYS if k in os.environ}
    env.update(extra or {})
    return env


def _log(deployment, text):
    logs = deployment.logs + text.rstrip() + "\n"
    if len(logs) > MAX_LOG_CHARS:  # keep the tail: the final error is what matters
        logs = "[earlier log truncated]\n" + logs[-MAX_LOG_CHARS:]
    deployment.logs = logs
    deployment.save(update_fields=["logs"])


def _run(deployment, args, cwd, env):
    _log(deployment, f"$ {' '.join(args)}")
    try:
        proc = subprocess.run(  # no shell: commands cannot chain or inject
            args, cwd=cwd, env=env, capture_output=True, text=True, timeout=STEP_TIMEOUT
        )
    except subprocess.TimeoutExpired:
        raise DeployError(f"Timed out: {' '.join(args)}")
    except FileNotFoundError:
        raise DeployError(f"Command not found: {args[0]}")
    _log(deployment, (proc.stdout + proc.stderr)[-20_000:])
    if proc.returncode != 0:
        raise DeployError(f"Command failed ({proc.returncode}): {' '.join(args)}")
    return proc


def fetch_source(deployment, dest: Path) -> str:
    project = deployment.project
    if project.source_type == "git":
        env = _clean_env({"GIT_ALLOW_PROTOCOL": "https", "GIT_TERMINAL_PROMPT": "0"})
        _run(
            deployment,
            ["git", "clone", "--depth", "1", "--branch", project.git_branch,
             "--", project.git_url, str(dest)],
            cwd=None, env=env,
        )
        sha = _run(deployment, ["git", "rev-parse", "HEAD"], cwd=dest, env=env)
        return sha.stdout.strip()

    dest.mkdir(parents=True)
    limit = settings.WORKSPACE_MAX_MB * 1024 * 1024
    with zipfile.ZipFile(project.source_archive.path) as zf:
        if sum(i.file_size for i in zf.infolist()) > limit:
            raise DeployError("Archive is too large once extracted.")
        zf.extractall(dest)  # paths were checked at upload time

    entries = list(dest.iterdir())
    if len(entries) == 1 and entries[0].is_dir():  # unwrap single top folder
        inner = entries[0].rename(dest.parent / "_unwrapped")
        for item in inner.iterdir():
            item.rename(dest / item.name)
        inner.rmdir()
    return ""


def run_deployment(deployment: Deployment):
    cfg = deployment.config_snapshot
    project = deployment.project

    busy = (
        Deployment.objects.filter(
            project=project,
            status=Deployment.Status.RUNNING,
            date__gte=timezone.now() - STALE_AFTER,
        )
        .exclude(pk=deployment.pk)
        .exists()
    )
    if busy:
        _log(deployment, "ERROR: another deployment of this project is still running.")
        deployment.status = Deployment.Status.FAILED
        deployment.save(update_fields=["status"])
        return

    deployment.status = Deployment.Status.RUNNING
    deployment.save(update_fields=["status"])
    try:
        if not getattr(settings, "LOCAL_WORKSPACE_ROOT", ""):
            raise DeployError("Publishing is not configured on this server.")

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            deployment.source_ref = fetch_source(deployment, src)

            missing = [f for f in cfg.get("required_files", []) if not (src / f).exists()]
            if missing:
                raise DeployError(f"Missing required files: {', '.join(missing)}")

            env = _clean_env(cfg.get("env_defaults"))
            for step in ("install_commands", "build_commands", "post_deploy_commands"):
                for command in cfg.get(step, []):
                    _run(deployment, shlex.split(command), cwd=src, env=env)

            workspace.reject_symlinks(src)
            workspace.publish(
                src, project, preserve=[".env", *cfg.get("writable_paths", [])]
            )
            _log(deployment, f"Published to {project.workspace_rel}")

            domain = project.domains.first()
            if domain:
                served = project.served_path
                if served.is_dir():
                    domain_cfg, _ = DomainConfig.objects.get_or_create(domain=domain)
                    write_htaccess(served, render_htaccess(domain, domain_cfg))
                else:
                    _log(deployment, "Served folder not found; domain settings skipped.")

        deployment.status = Deployment.Status.SUCCESS
        project.status = Project.Status.ACTIVE
        project.save(update_fields=["status"])
    except (DeployError, workspace.WorkspaceError) as exc:
        _log(deployment, f"ERROR: {exc}")
        deployment.status = Deployment.Status.FAILED
    except (OSError, zipfile.BadZipFile):
        logger.exception("Deployment %s: filesystem error", deployment.pk)
        _log(deployment, "ERROR: filesystem error while deploying.")
        deployment.status = Deployment.Status.FAILED
    except Exception:
        logger.exception("Deployment %s crashed", deployment.pk)
        _log(deployment, "ERROR: unexpected internal error.")
        deployment.status = Deployment.Status.FAILED
    deployment.save()