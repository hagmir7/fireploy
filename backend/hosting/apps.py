from django.apps import AppConfig


class HostingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "hosting"
    # Preserve existing migration records, content types, permissions and table names.
    label = "main"

    def ready(self):
        from . import signals  # noqa: F401
