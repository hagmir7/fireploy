import logging
from pathlib import PurePosixPath

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction

from ..exceptions import CPanelConflict, CPanelError, CPanelValidationError, ResourceAlreadyExists, ResourceNotFound
from ..models import Domain, Project
from .client import CPanelClient
from .domains import DOMAIN_RE, normalize_docroot
from .subdomains import SubdomainService
from .workspace import CPANEL_HOME, fileman_rows

logger = logging.getLogger(__name__)


def platform_domain():
    root = settings.PLATFORM_DOMAIN
    if settings.CPANEL_USERNAME == CPANEL_HOME.name and settings.CPANEL_PASSWORD and DOMAIN_RE.fullmatch(root):
        return root
    return ""


def default_domain_docroot(project, public_root=None):
    if public_root is None and getattr(project.template, "deploy_config", None) is None:
        raise CPanelValidationError("The project needs a template with a deployment configuration.")
    try:
        relative = project.public_root if public_root is None else PurePosixPath(public_root)
    except ValidationError as error:
        raise CPanelValidationError("The template document root must stay inside the project.") from error
    if relative.is_absolute() or ".." in relative.parts:
        raise CPanelValidationError("The template document root must stay inside the project.")
    path = normalize_docroot(str(PurePosixPath(project.workspace_rel) / relative))
    if len(path) > 255:
        raise CPanelValidationError("The template document root is too long.")
    return path


@transaction.atomic
def reserve_default_domain(project, label):
    domain, created = Domain.objects.get_or_create(
        name=f"{label}.{platform_domain()}",
        defaults={
            "owner": project.owner,
            "project": project,
            "kind": Domain.Kind.SUBDOMAIN,
            "docroot": default_domain_docroot(project),
        },
    )
    if not created:
        return None
    project.domain = domain.name
    project.docroot = domain.docroot
    project.save(update_fields=["domain", "docroot"])
    return domain


def _canonical_docroot(path):
    path = path.removeprefix("home:").strip("/")
    return f"public_html/{path[4:]}" if path.startswith("www/") else path


def _public_directory_exists(client, project, desired_root):
    workspace = PurePosixPath(project.workspace_rel)
    parent = workspace
    for component in PurePosixPath(desired_root).relative_to(workspace).parts:
        response = client.api2("Fileman", "listfiles", dir=str(parent), timeout=(5, 10))
        if not any(row.get("file") == component and row.get("type") == "dir" for row in fileman_rows(response)):
            return False
        parent /= component
    return True


@transaction.atomic
def configure_default_domain(pk, *, public_root=None):
    domain = Domain.objects.select_for_update().get(pk=pk)
    project = domain.project
    if project is None:
        return
    label, _, root = domain.name.partition(".")
    try:
        desired_root = default_domain_docroot(project, public_root)
        if domain.status == Domain.Status.ACTIVE and domain.docroot == desired_root:
            return
        if root != platform_domain():
            raise CPanelError("The reserved domain differs from the configured platform domain.")
        with CPanelClient(settings.CPANEL_USERNAME, settings.CPANEL_PASSWORD) as client:
            if not _public_directory_exists(client, project, desired_root):
                domain.status = Domain.Status.PENDING
                domain.save(update_fields=["status", "updated_at"])
                return
            service = SubdomainService(client)
            expected_root = _canonical_docroot(desired_root)
            try:
                subdomain = service.get(domain.name)
            except ResourceNotFound:
                try:
                    subdomain = service.create_subdomain(label, rootdomain=root, docroot=expected_root)
                except ResourceAlreadyExists:
                    subdomain = service.get(domain.name)
            recorded_root = _canonical_docroot(domain.docroot)
            if (
                subdomain.fqdn == domain.name and recorded_root != expected_root
                and _canonical_docroot(subdomain.docroot) == recorded_root
            ):
                subdomain = service.change_docroot(domain.name, expected_root)
            if subdomain.fqdn != domain.name or _canonical_docroot(subdomain.docroot) != expected_root:
                raise CPanelConflict("The subdomain points to a different project directory.")
    except CPanelError as exc:
        logger.warning("Default domain setup failed for %s: %s", domain.name, exc)
        domain.status = Domain.Status.FAILED
    else:
        domain.status = Domain.Status.ACTIVE
        domain.docroot = desired_root
        Project.objects.filter(pk=project.pk).update(docroot=desired_root)
    domain.save(update_fields=["status", "docroot", "updated_at"])
