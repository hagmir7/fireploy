import logging
import re
from dataclasses import asdict

from django.conf import settings
from django.db.models import ProtectedError
from django.utils import timezone
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import action, api_view, authentication_classes, permission_classes
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import (
    SAFE_METHODS,
    AllowAny,
    BasePermission,
    IsAdminUser,
    IsAuthenticated,
    IsAuthenticatedOrReadOnly,
)
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from . import serializers
from .deploy import DeployError, DeploymentInProgress, reconcile_deployments, review_deployment_source, start_deployment
from .exceptions import (
    CPanelConflict,
    CPanelError,
    CPanelTimeout,
    CPanelValidationError,
    ResourceAlreadyExists,
    ResourceNotFound,
)
from .models import Deployment, Domain, DomainConfig, Item, Project, Technology, Template, TemplateCategory
from .serializers import (
    DeploymentSerializer,
    DomainCreateSerializer,
    ItemSerializer,
    ProjectSerializer,
    SubdomainCreateSerializer,
    SubdomainDocrootSerializer,
    SubdomainListSerializer,
    TechnologySerializer,
    TemplateCategorySerializer,
    TemplateSerializer,
)
from .services import CPanelClient, DomainService, SubdomainService
from .services.git_source import git_sync_report, sync_git_source
from .services.project_domains import configure_default_domain, platform_domain, reserve_default_domain
from .services.workspace import WorkspaceProvisioningError, provision_workspace

logger = logging.getLogger(__name__)


class WorkspaceUnavailable(APIException):
    status_code = 502
    default_detail = "Could not prepare your workspace. Try again later."
    default_code = "workspace_unavailable"


class DeploymentConflict(APIException):
    status_code = 409
    default_code = "deployment_in_progress"



DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?!-)([a-z0-9-]{1,63}(?<!-)\.)+[a-z]{2,63}$", re.IGNORECASE
)


def _error_response(exc, domain=None):
    """Map hosting exceptions to HTTP responses (most specific first)."""
    if isinstance(exc, CPanelValidationError):
        code = status.HTTP_400_BAD_REQUEST
    elif isinstance(exc, ResourceNotFound):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, (ResourceAlreadyExists, CPanelConflict)):
        code = status.HTTP_409_CONFLICT
    elif isinstance(exc, CPanelTimeout):
        code = status.HTTP_504_GATEWAY_TIMEOUT
    else:
        code = status.HTTP_502_BAD_GATEWAY
    body = {"detail": str(exc)}
    if domain:
        body["domain"] = domain
    return Response(body, status=code)


def _client():
    return CPanelClient(settings.CPANEL_USERNAME, settings.CPANEL_PASSWORD)


class SubdomainAdminView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAdminUser]

    def configured(self):
        if not settings.CPANEL_USERNAME or not settings.CPANEL_PASSWORD:
            return Response(
                {"detail": "cPanel credentials are not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return None


class DomainCreateView(SubdomainAdminView):
    """
    GET  /domains   -> list addon domains
    POST /domains   -> add an addon domain
    {
      "domain": "example.com",
      "docroot": "public_html/example.com",      # optional
      "subdomain": "examplecom",                 # optional
      "ftp_user": "...", "ftp_password": "...",  # optional, both or neither
      "method": "api"                            # optional: "api" (default) or "form"
    }
    """

    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAdminUser]

    def get(self, request):
        unavailable = self.configured()
        if unavailable is not None:
            return unavailable
        try:
            with _client() as client:
                domains = DomainService(client).list_domains()
        except CPanelError as exc:
            return _error_response(exc)

        results = [asdict(d) for d in domains]
        return Response({"count": len(results), "results": results})

    def post(self, request):
        unavailable = self.configured()
        if unavailable is not None:
            return unavailable
        serializer = DomainCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        domain = data["domain"]

        try:
            with _client() as client:
                result = DomainService(client).add_domain(
                    domain,
                    docroot=data.get("docroot"),
                    subdomain=data.get("subdomain"),
                    ftp_user=data.get("ftp_user"),
                    ftp_password=data.get("ftp_password"),
                    method=data.get("method", "api"),
                    wait=False,  # polling can take ~2 min; don't block the request
                )
        except CPanelError as exc:
            return _error_response(exc, domain)

        body = {"domain": result.domain, "messages": result.messages}
        if result.created:
            return Response(
                {"detail": "Added.", **body}, status=status.HTTP_201_CREATED
            )
        return Response(
            {"detail": "Submitted, not listed yet. Check again shortly.", **body},
            status=status.HTTP_202_ACCEPTED,
        )


class DomainDocrootView(SubdomainAdminView):
    """PATCH /domains/<domain>/docroot   {"docroot": "public_html/site-v2"}"""

    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAdminUser]

    def patch(self, request, domain):
        domain = domain.strip().lower()
        serializer = SubdomainDocrootSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        docroot = serializer.validated_data["docroot"]
        unavailable = self.configured()
        if unavailable is not None:
            return unavailable

        try:
            with _client() as client:
                updated = DomainService(client).change_docroot(domain, docroot)
        except CPanelError as exc:
            return _error_response(exc, domain)

        return Response({"detail": "Document root updated.", **asdict(updated)})


class DomainDeleteView(SubdomainAdminView):
    """DELETE /domains/<domain>"""

    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAdminUser]

    def delete(self, request, domain):
        unavailable = self.configured()
        if unavailable is not None:
            return unavailable
        domain = domain.strip().lower()
        if not DOMAIN_RE.match(domain):
            return Response(
                {"detail": "Invalid domain name."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with _client() as client:
                gone = DomainService(client).delete_domain(domain)  # method="api"
        except ResourceNotFound:
            return Response(
                {"detail": "Not configured, nothing to delete.", "domain": domain},
                status=status.HTTP_404_NOT_FOUND,
            )
        except CPanelError as exc:
            return _error_response(exc, domain)

        if gone:
            return Response({"detail": "Deleted.", "domain": domain})

        return Response(
            {"detail": "Still listed, check cPanel.", "domain": domain},
            status=status.HTTP_409_CONFLICT,
        )


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    return Response({"status": "ok"})


class ItemViewSet(ModelViewSet):
    """Public example data; signed-in users may create, update, and delete."""

    queryset = Item.objects.all()
    serializer_class = ItemSerializer
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticatedOrReadOnly]


class SubdomainCreateView(SubdomainAdminView):
    """List or create subdomains on the shared cPanel account (staff only)."""

    def get(self, request):
        serializer = SubdomainListSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        unavailable = self.configured()
        if unavailable is not None:
            return unavailable
        try:
            with _client() as client:
                results = SubdomainService(client).list_subdomains(**serializer.validated_data)
        except CPanelError as exc:
            return _error_response(exc)
        return Response({"count": len(results), "results": [asdict(s) for s in results]})

    def post(self, request):
        serializer = SubdomainCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        unavailable = self.configured()
        if unavailable is not None:
            return unavailable
        try:
            with _client() as client:
                created = SubdomainService(client).create_subdomain(**serializer.validated_data)
        except CPanelError as exc:
            return _error_response(exc)
        return Response(asdict(created), status=status.HTTP_201_CREATED)


class SubdomainDocrootView(SubdomainAdminView):
    """Change the document root of an existing subdomain (staff only)."""

    def patch(self, request, fqdn):
        fqdn = fqdn.strip().lower()
        if not DOMAIN_RE.fullmatch(fqdn):
            return Response({"detail": "Invalid subdomain name."}, status=status.HTTP_400_BAD_REQUEST)
        serializer = SubdomainDocrootSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        unavailable = self.configured()
        if unavailable is not None:
            return unavailable
        try:
            with _client() as client:
                updated = SubdomainService(client).change_docroot(fqdn, **serializer.validated_data)
        except CPanelError as exc:
            return _error_response(exc)
        return Response({"detail": "Document root updated.", **asdict(updated)})




# ----


class IsAdminOrReadOnly(BasePermission):
    """Anyone can read the catalog; only staff can change it."""

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or bool(
            request.user and request.user.is_staff
        )


class CatalogViewSet(ModelViewSet):
    permission_classes = [IsAdminOrReadOnly]

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(status=status.HTTP_409_CONFLICT)


class TemplateCategoryViewSet(CatalogViewSet):
    queryset = TemplateCategory.objects.all()
    serializer_class = TemplateCategorySerializer


class TechnologyViewSet(CatalogViewSet):
    queryset = Technology.objects.all()
    serializer_class = TechnologySerializer


class TemplateViewSet(CatalogViewSet):
    queryset = Template.objects.select_related("category", "technology", "deploy_config")
    serializer_class = TemplateSerializer
    def get_queryset(self):
        filters = {}
        for key in ("category", "technology"):
            value = self.request.query_params.get(key)
            if value is not None:
                if not value.isascii() or not value.isdecimal() or len(value) > 18:
                    raise ValidationError({key: "Select a valid ID."})
                filters[f"{key}_id"] = int(value)
        return super().get_queryset().filter(**filters)



class ProjectViewSet(ModelViewSet):
    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]  # zip upload
    lookup_value_regex = r"(?:[0-9]{1,19}|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})"

    def get_queryset(self):
        qs = Project.objects.select_related("technology", "template").prefetch_related("domains")
        user = self.request.user
        return qs if user.is_staff else qs.filter(owner=user)

    def get_object(self):
        identifier = self.kwargs["pk"]
        lookup = {"pk": identifier} if identifier.isdecimal() else {"uuid": identifier}
        project = get_object_or_404(self.filter_queryset(self.get_queryset()), **lookup)
        self.check_object_permissions(self.request, project)
        return project

    def perform_create(self, serializer):
        label = serializer.validated_data.pop("default_subdomain", None)
        project = serializer.save(owner=self.request.user)
        domain = None
        try:
            if label:
                domain = reserve_default_domain(project, label)
                if domain is None:
                    raise ValidationError({"default_subdomain": "Choose another subdomain."})
            provision_workspace(project.owner_id, project.slug)
        except (ValidationError, WorkspaceProvisioningError, CPanelValidationError) as exc:
            if domain is not None:
                domain.delete()
            if project.source_archive:
                project.source_archive.delete(save=False)
            project.delete()
            if isinstance(exc, WorkspaceProvisioningError):
                logger.error("Workspace setup failed: %s", exc)
                raise WorkspaceUnavailable() from exc
            if isinstance(exc, CPanelValidationError):
                raise ValidationError({"template": str(exc)}) from exc
            raise
        if project.source_type == Project.Source.GIT:
            project._git_sync_result = sync_git_source(project)
        if domain is not None:
            configure_default_domain(domain.pk)

    @action(detail=False, methods=["get"], url_path="domain-options")
    def domain_options(self, request):
        return Response({"platform_domain": platform_domain()})

    @action(detail=True, methods=["post"], url_path="retry-default-domain")
    def retry_default_domain(self, request, pk=None):
        project = self.get_object()
        domain = project.domains.filter(name=project.domain, kind=Domain.Kind.SUBDOMAIN, parent__isnull=True).first()
        if domain is None:
            raise ValidationError("This project has no default domain.")
        configure_default_domain(domain.pk)
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, methods=["post"], url_path="sync-source")
    def sync_source(self, request, pk=None):
        project = self.get_object()
        if project.source_type != Project.Source.GIT:
            raise ValidationError("Only Git projects can sync source code.")
        state = sync_git_source(project)
        if not state["error"] and project.domain:
            domain = project.domains.filter(name=project.domain, kind=Domain.Kind.SUBDOMAIN, parent__isnull=True).first()
            if domain is not None:
                configure_default_domain(domain.pk)
        return Response(git_sync_report(project, state))

    @action(detail=True, methods=["get", "post"], url_path="deployment-approval", permission_classes=[IsAdminUser])
    def deployment_approval(self, request, pk=None):
        project = self.get_object()
        expected = request.data.get("revision") if request.method == "POST" and isinstance(request.data, dict) else None
        if request.method == "POST" and (not isinstance(expected, str) or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", expected)):
            raise ValidationError({"revision": "Review the current source revision before approving."})
        try:
            result = review_deployment_source(project, expected_revision=expected)
        except DeploymentInProgress as error:
            raise DeploymentConflict(str(error)) from error
        except DeployError as error:
            raise ValidationError(str(error)) from error
        if request.method == "POST":
            logger.info("Staff user %s approved deployment revision %s for project %s", request.user.pk, expected, project.uuid)
        return Response(result)


class DeploymentViewSet(ModelViewSet):
    serializer_class = DeploymentSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = Deployment.objects.select_related("project")
        user = self.request.user
        if not user.is_staff:
            qs = qs.filter(project__owner=user)
        project_id = self.request.query_params.get("project")
        return qs.filter(project_id=project_id) if project_id else qs

    def perform_create(self, serializer):
        project = serializer.validated_data["project"]
        try:
            serializer.instance = start_deployment(project)
        except DeploymentInProgress as error:
            raise DeploymentConflict(str(error)) from error

    def list(self, request, *args, **kwargs):
        running = self.get_queryset().filter(status=Deployment.Status.RUNNING)
        for project in Project.objects.filter(deployments__in=running).distinct():
            reconcile_deployments(project)
        return super().list(request, *args, **kwargs)



def _record_kwargs(data):
    d = dict(data)
    d["rtype"] = d.pop("type")
    return d


# This draft viewset stays off the router until the per-user DNS services and serializers exist.
class DomainViewSet(ModelViewSet):
    """
    /domains/                       GET list, POST add (addon or subdomain)
    /domains/<id>/                  GET, PATCH {"project": id}, DELETE
    /domains/<id>/verify/           POST  check DNS TXT, then create it in cPanel
    /domains/<id>/config/           GET, PATCH domain settings
    /domains/<id>/zone/             GET list DNS records, POST add a record
    /domains/<id>/zone/<line>/      PATCH, DELETE one record
    """

    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        qs = Domain.objects.select_related("parent", "project")
        user = self.request.user
        if not user.is_staff:
            qs = qs.filter(owner=user)
        params = self.request.query_params
        if params.get("kind"):
            qs = qs.filter(kind=params["kind"])
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        return qs

    def get_serializer_class(self):
        return serializers.DomainUpdateSerializer if self.action == "partial_update" else serializers.DomainSerializer

    # -- create / provision ------------------------------------------------
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data["name"]
        parent = serializer.validated_data.get("parent")

        domain = serializer.save(
            owner=request.user,
            kind=Domain.Kind.SUBDOMAIN if parent else Domain.Kind.ADDON,
            docroot=f"public_html/sites/{request.user.pk}/{name}",
            status=Domain.Status.PENDING,
            verified_at=parent.verified_at if parent else None,  # parent is verified
        )
        if parent:
            return self._provision(domain, ok_status=status.HTTP_201_CREATED)
        return Response(serializers.DomainSerializer(domain).data, status=status.HTTP_201_CREATED)

    def _provision(self, domain, ok_status=status.HTTP_200_OK):
        domain.status = Domain.Status.PROVISIONING
        domain.save(update_fields=["status"])
        try:
            with _client() as client:
                if domain.kind == Domain.Kind.ADDON:
                    created = DomainService(client).add_domain(
                        domain.name, docroot=domain.docroot, method="api", wait=False
                    ).created
                else:
                    label = domain.name[: -len(domain.parent.name) - 1]
                    SubdomainService(client).add_subdomain(
                        label, domain.parent.name, domain.docroot
                    )
                    created = True
        except CPanelError as exc:
            domain.status = Domain.Status.FAILED
            domain.save(update_fields=["status"])
            return _error_response(exc, domain.name)

        domain.status = Domain.Status.ACTIVE if created else Domain.Status.PROVISIONING
        domain.save(update_fields=["status"])
        return Response(
            serializers.DomainSerializer(domain).data,
            status=ok_status if created else status.HTTP_202_ACCEPTED,
        )

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        domain = self.get_object()

        if domain.status == Domain.Status.ACTIVE:
            return Response(serializers.DomainSerializer(domain).data)

        if domain.status == Domain.Status.PROVISIONING:  # re-check the cPanel list
            try:
                with _client() as client:
                    listed = DomainService(client).exists(domain.name)
            except CPanelError as exc:
                return _error_response(exc, domain.name)
            if listed:
                domain.status = Domain.Status.ACTIVE
                domain.save(update_fields=["status"])
            return Response(
                serializers.DomainSerializer(domain).data,
                status=status.HTTP_200_OK if listed else status.HTTP_202_ACCEPTED,
            )

        if not domain.verified_at:
            from .services.dns import check_txt_verification

            if not check_txt_verification(domain.name, domain.verification_token):
                return Response(
                    {"detail": "TXT record not found yet. DNS changes can take a while.",
                     "verification_record": serializers.DomainSerializer(domain).data["verification_record"]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            domain.verified_at = timezone.now()
            domain.save(update_fields=["verified_at"])
        return self._provision(domain)

    # -- delete --------------------------------------------------------------
    def destroy(self, request, *args, **kwargs):
        domain = self.get_object()
        if domain.subdomains.exists():
            return Response(
                {"detail": "Delete its subdomains first.", "domain": domain.name},
                status=status.HTTP_409_CONFLICT,
            )
        if domain.status in (Domain.Status.ACTIVE, Domain.Status.PROVISIONING):
            try:
                with _client() as client:
                    if domain.kind == Domain.Kind.ADDON:
                        if not DomainService(client).delete_domain(domain.name):
                            return Response(
                                {"detail": "Still listed, check cPanel.", "domain": domain.name},
                                status=status.HTTP_409_CONFLICT,
                            )
                    else:
                        SubdomainService(client).delete_subdomain(domain.name)
            except ResourceNotFound:
                pass  # already gone from cPanel
            except CPanelError as exc:
                return _error_response(exc, domain.name)
        domain.delete()  # files in the docroot are NOT deleted
        return Response(status=status.HTTP_204_NO_CONTENT)

    # -- settings ------------------------------------------------------------
    @action(detail=True, methods=["get", "patch"], url_path="config")
    def config(self, request, pk=None):
        domain = self.get_object()
        cfg, _ = DomainConfig.objects.get_or_create(domain=domain)
        if request.method == "PATCH":
            serializer = serializers.DomainConfigSerializer(cfg, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
        else:
            serializer = serializers.DomainConfigSerializer(cfg)
        return Response(serializer.data)

    # -- zone editor -----------------------------------------------------------
    def _zone_domain(self):
        domain = self.get_object()
        if domain.kind != Domain.Kind.ADDON:
            return None, Response(
                {"detail": "Subdomains use their parent domain's zone."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if domain.status != Domain.Status.ACTIVE:
            return None, Response(
                {"detail": "Domain is not active yet."}, status=status.HTTP_409_CONFLICT
            )
        return domain, None

    @action(detail=True, methods=["get", "post"], url_path="zone")
    def zone(self, request, pk=None):
        from .services.dns import ZoneService

        domain, error = self._zone_domain()
        if error:
            return error

        data = None
        if request.method == "POST":
            serializer = serializers.ZoneRecordSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = _record_kwargs(serializer.validated_data)

        try:
            with _client() as client:
                zone = ZoneService(client)
                if data is not None:
                    zone.add_record(domain.name, **data)
                    return Response({"detail": "Record added."}, status=status.HTTP_201_CREATED)
                records = zone.list_records(domain.name)
        except CPanelError as exc:
            return _error_response(exc, domain.name)

        results = [asdict(r) for r in records]
        return Response({"domain": domain.name, "count": len(results), "results": results})

    @action(detail=True, methods=["patch", "delete"], url_path=r"zone/(?P<line>\d+)")
    def zone_record(self, request, pk=None, line=None):
        from .services.dns import ZoneService

        domain, error = self._zone_domain()
        if error:
            return error
        line = int(line)

        if request.method == "DELETE":
            expect_type = request.query_params.get("type")
            expect_name = request.query_params.get("name")
            if not expect_type or not expect_name:
                return Response(
                    {"detail": "Query params 'type' and 'name' of the record are required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            call = lambda zone: zone.delete_record(  # noqa: E731
                domain.name, line, expect_type=expect_type, expect_name=expect_name
            )
            message = "Record deleted."
        else:
            serializer = serializers.ZoneRecordUpdateSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = _record_kwargs(serializer.validated_data)
            call = lambda zone: zone.update_record(domain.name, line, **data)  # noqa: E731
            message = "Record updated."

        try:
            with _client() as client:
                call(ZoneService(client))
        except CPanelError as exc:
            return _error_response(exc, domain.name)
        return Response({"detail": message})
