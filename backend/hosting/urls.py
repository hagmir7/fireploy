from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    DomainCreateView,
    DomainDeleteView,
    DomainDocrootView,
    ItemViewSet,
    SubdomainCreateView,
    SubdomainDocrootView,
    health,
)

from .zone_views import (
    ZoneListView, ZoneRecordsView, ZoneRecordView, ZoneUpsertView,
    ZonePolicyView, ZoneExportView, ZoneBulkView,
)

from .mysql_views import MySQLDatabasesView

router = DefaultRouter()
router.register("items", ItemViewSet, basename="item")

urlpatterns = [
    path("mysql/databases/", MySQLDatabasesView.as_view(), name="mysql-databases"),
    path("mysql/databases", MySQLDatabasesView.as_view()),
    path("domains/", DomainCreateView.as_view()),
    path("domains/<str:domain>/docroot/", DomainDocrootView.as_view()),
    path("domains/<str:domain>/", DomainDeleteView.as_view()),
    path("subdomains/", SubdomainCreateView.as_view(), name="subdomain-create"),
    path("subdomains", SubdomainCreateView.as_view()),
    path("subdomains/<str:fqdn>/docroot/", SubdomainDocrootView.as_view(), name="subdomain-docroot"),
    path("subdomains/<str:fqdn>/docroot", SubdomainDocrootView.as_view()),
    path("health/", health, name="health"),
    path("", include(router.urls)),
    path("domains", DomainCreateView.as_view(), name="domain-create"),
    path("domains/<str:domain>/docroot", DomainDocrootView.as_view(), name="domain-docroot"),
    path("domains/<str:domain>", DomainDeleteView.as_view(), name="domain-delete"),
]


# Canonical trailing slashes support the existing frontend API proxy.
for route, view, name, extra in [
    ("zones", ZoneListView, "zone-list", {}),
    ("zones/<str:zone>/records", ZoneRecordsView, "zone-records", {}),
    ("zones/<str:zone>/records/<int:line_index>", ZoneRecordView, "zone-record", {}),
    ("zones/<str:zone>/upsert", ZoneUpsertView, "zone-upsert", {}),
    ("zones/<str:zone>/spf", ZonePolicyView, "zone-spf", {"policy": "spf"}),
    ("zones/<str:zone>/dmarc", ZonePolicyView, "zone-dmarc", {"policy": "dmarc"}),
    ("zones/<str:zone>/export", ZoneExportView, "zone-export", {}),
    ("zones/<str:zone>/bulk", ZoneBulkView, "zone-bulk", {}),
]:
    urlpatterns.append(path(route + "/", view.as_view(), extra, name=name))
    urlpatterns.append(path(route, view.as_view(), extra))
