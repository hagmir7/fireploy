from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .database_views import UserDatabasesView
from .mysql_views import MySQLDatabasesView
from .views import (
    DeploymentViewSet,
    DomainCreateView,
    DomainDeleteView,
    DomainDocrootView,
    ItemViewSet,
    ProjectViewSet,
    SubdomainCreateView,
    SubdomainDocrootView,
    TechnologyViewSet,
    TemplateCategoryViewSet,
    TemplateViewSet,
    health,
)
from .zone_views import (
    ZoneBulkView,
    ZoneExportView,
    ZoneListView,
    ZonePolicyView,
    ZoneRecordsView,
    ZoneRecordView,
    ZoneUpsertView,
)

router = DefaultRouter()
router.register("items", ItemViewSet, basename="item")
router.register("template-categories", TemplateCategoryViewSet, basename="template-category")
router.register("technologies", TechnologyViewSet, basename="technology")
router.register("templates", TemplateViewSet, basename="template")
router.register("projects", ProjectViewSet, basename="project")
router.register("deployments", DeploymentViewSet, basename="deployment")


def slash_optional(route, view, name=None, kwargs=None):
    """
    Return two URL patterns for a route: the canonical one with a trailing
    slash (named, used by the frontend API proxy) and one without it.
    """
    return [
        path(f"{route}/", view.as_view(), kwargs, name=name),
        path(route, view.as_view(), kwargs),
    ]


urlpatterns = [
    path("health/", health, name="health"),
    # MySQL
    *slash_optional("mysql/databases", MySQLDatabasesView, "mysql-databases"),
    *slash_optional("workspace-databases", UserDatabasesView, "workspace-databases"),
    *slash_optional("domains", DomainCreateView, "domain-create"),
    *slash_optional("domains/<str:domain>/docroot", DomainDocrootView, "domain-docroot"),
    *slash_optional("domains/<str:domain>", DomainDeleteView, "domain-delete"),
    # Additional aliases for staff-only cPanel operations.
    *slash_optional("cpanel/domains", DomainCreateView, "cpanel-domain-create"),
    *slash_optional("cpanel/domains/<str:domain>/docroot", DomainDocrootView, "cpanel-domain-docroot"),
    *slash_optional("cpanel/domains/<str:domain>", DomainDeleteView, "cpanel-domain-delete"),
    # Subdomains
    *slash_optional("subdomains", SubdomainCreateView, "subdomain-create"),
    *slash_optional("subdomains/<str:fqdn>/docroot", SubdomainDocrootView, "subdomain-docroot"),
]

# DNS zone management.
zone_routes = [
    ("zones", ZoneListView, "zone-list", None),
    ("zones/<str:zone>/records", ZoneRecordsView, "zone-records", None),
    ("zones/<str:zone>/records/<int:line_index>", ZoneRecordView, "zone-record", None),
    ("zones/<str:zone>/upsert", ZoneUpsertView, "zone-upsert", None),
    ("zones/<str:zone>/spf", ZonePolicyView, "zone-spf", {"policy": "spf"}),
    ("zones/<str:zone>/dmarc", ZonePolicyView, "zone-dmarc", {"policy": "dmarc"}),
    ("zones/<str:zone>/export", ZoneExportView, "zone-export", None),
    ("zones/<str:zone>/bulk", ZoneBulkView, "zone-bulk", None),
]

for route, view, name, kwargs in zone_routes:
    urlpatterns += slash_optional(route, view, name, kwargs)

# Router goes last so its generic routes never shadow the explicit ones above.
urlpatterns.append(path("", include(router.urls)))
