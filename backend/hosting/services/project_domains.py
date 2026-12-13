import logging
from pathlib import PurePosixPath

from django.conf import settings
from django.db import transaction

from ..exceptions import CPanelConflict, CPanelError, ResourceAlreadyExists, ResourceNotFound
from ..models import Domain
from .client import CPanelClient
from .domains import DOMAIN_RE
from .subdomains import SubdomainService
from .workspace import CPANEL_HOME

logger = logging.getLogger(__name__)


def platform_domain():
    root = settings.PLATFORM_DOMAIN
    if settings.CPANEL_USERNAME == CPANEL_HOME.name and settings.CPANEL_PASSWORD and DOMAIN_RE.fullmatch(root):
        return root
    return ""


@transaction.atomic
def reserve_default_domain(project, label):
    docroot = str(PurePosixPath(project.workspace_rel) / "published" / project.template.deploy_config.document_root)
    domain, created = Domain.objects.get_or_create(
        name=f"{label}.{platform_domain()}",
        defaults={
            "owner": project.owner,
            "project": project,
            "kind": Domain.Kind.SUBDOMAIN,
            "docroot": docroot,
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


@transaction.atomic
def configure_default_domain(pk):
    domain = Domain.objects.select_for_update().get(pk=pk)
    if domain.status == Domain.Status.ACTIVE:
        return

    label, _, root = domain.name.partition(".")
    try:
        if root != platform_domain():
            raise CPanelError("The reserved domain differs from the configured platform domain.")
        with CPanelClient(settings.CPANEL_USERNAME, settings.CPANEL_PASSWORD) as client:
            service = SubdomainService(client)
            expected_root = _canonical_docroot(domain.docroot)
            try:
                subdomain = service.get(domain.name)
            except ResourceNotFound:
                try:
                    subdomain = service.create_subdomain(label, rootdomain=root, docroot=expected_root)
                except ResourceAlreadyExists:
                    subdomain = service.get(domain.name)
            if subdomain.fqdn != domain.name or _canonical_docroot(subdomain.docroot) != expected_root:
                raise CPanelConflict("The subdomain points to a different project directory.")
    except CPanelError as exc:
        logger.warning("Default domain setup failed for %s: %s", domain.name, exc)
        domain.status = Domain.Status.FAILED
    else:
        domain.status = Domain.Status.ACTIVE
    domain.save(update_fields=["status", "updated_at"])
