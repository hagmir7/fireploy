from django.contrib import admin
from django.urls import include, path
from hosting.auth_views import auth_options, profile

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/options", auth_options),
    path("api/auth/profile", profile),
    path("api/auth/", include("allauth.headless.urls")),
    path("accounts/", include("allauth.urls")),
    path("api/", include("hosting.urls")),
]
