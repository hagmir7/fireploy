import re
from dataclasses import asdict

from django.conf import settings
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import (
    AllowAny,
    IsAdminUser,
    IsAuthenticatedOrReadOnly,
)
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from hosting.exceptions import (
    CPanelConflict,
    CPanelError,
    CPanelTimeout,
    CPanelValidationError,
    ResourceAlreadyExists,
    ResourceNotFound,
)
from hosting.services import CPanelClient, DomainService, SubdomainService

from .models import Item
from .serializers import (
    DomainCreateSerializer, ItemSerializer, SubdomainCreateSerializer, SubdomainDocrootSerializer,
    SubdomainListSerializer,
)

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
