import secrets
import uuid
from pathlib import PurePosixPath

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils.text import slugify

from .services.workspace import project_rel
from .workspace import project_local_path


class Item(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.title


class TemplateCategory(models.Model):
    """Backend, Frontend, Database..."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=255, blank=True)  # icon name or URL

    class Meta:
        verbose_name_plural = "template categories"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Technology(models.Model):
    """PHP, Python, Node.js..."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        verbose_name_plural = "technologies"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Template(models.Model):
    """Laravel, Flask, Next.js, React..."""

    category = models.ForeignKey(TemplateCategory, on_delete=models.PROTECT, related_name="templates")
    technology = models.ForeignKey(Technology, on_delete=models.PROTECT, related_name="templates")
    name = models.CharField(max_length=100, unique=True)
    icon = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class UserDatabase(models.Model):
    class Kind(models.TextChoices):
        MANAGED = "managed", "Fireploy MySQL"
        EXTERNAL = "external", "External MySQL"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="hosting_databases")
    label = models.CharField(max_length=100)
    kind = models.CharField(max_length=8, choices=Kind.choices)
    host = models.CharField(max_length=253)
    port = models.PositiveIntegerField(default=3306)
    name = models.CharField(max_length=64)
    username = models.CharField(max_length=128)
    encrypted_password = models.TextField(editable=False)

    class Meta:
        ordering = ["label", "pk"]
        constraints = [models.UniqueConstraint(fields=["owner", "label"], name="unique_hosting_database_label")]

    def __str__(self):
        return self.label


class Project(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    class Source(models.TextChoices):
        UPLOAD = "upload", "Upload"
        GIT = "git", "Git repository"


    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="projects")
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    technology = models.ForeignKey(Technology, on_delete=models.PROTECT, related_name="projects")
    template = models.ForeignKey(
        Template,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="projects",
    )
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=63, editable=False)
    domain = models.CharField(max_length=253, blank=True)
    docroot = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    source_type = models.CharField(max_length=10, choices=Source.choices, default=Source.UPLOAD)
    source_archive = models.FileField(
        upload_to="project_uploads/%Y/%m/",
        null=True, blank=True,
        validators=[FileExtensionValidator(["zip"])],
    )
    git_url = models.URLField(max_length=500, blank=True)
    git_branch = models.CharField(max_length=100, blank=True, default="main")
    approved_deployment_source = models.CharField(max_length=64, blank=True, editable=False)
    database = models.ForeignKey(UserDatabase, null=True, blank=True, on_delete=models.RESTRICT, related_name="projects")

    @property
    def workspace_rel(self) -> str:
        """Project directory relative to the cPanel account home."""
        return project_rel(self.owner_id, self.slug)

    @property
    def workspace_path(self):
        """Local filesystem path under LOCAL_WORKSPACE_ROOT."""
        return project_local_path(self.owner_id, self.slug)

    @property
    def public_root(self):
        config = getattr(self.template, "deploy_config", None)
        root = PurePosixPath(config.document_root if config else "")
        if root.is_absolute() or ".." in root.parts:
            raise ValidationError("The document root must stay inside the project.")
        return root

    @property
    def served_path(self):
        return self.workspace_path.joinpath(*self.public_root.parts)

    def save(self, *args, **kwargs):
        if not self.slug:
            name = slugify(self.name).replace("_", "-").strip("-")[:46].rstrip("-")
            self.slug = f"{name or 'project'}-{secrets.token_hex(8)}"
        return super().save(*args, **kwargs)

    class Meta:
        db_table = "main_hosting_project"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "name"], name="unique_project_name_per_owner"
            ),
            models.UniqueConstraint(
                fields=["owner", "slug"], name="unique_project_slug_per_owner"
            ),
        ]

    def __str__(self):
        return self.name


class Deployment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="deployments")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    logs = models.TextField(blank=True)
    date = models.DateTimeField(auto_now_add=True)
    source_ref = models.CharField(max_length=64, blank=True)  # git commit SHA
    config_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "main_hosting_deployment"
        ordering = ["-date"]

    def __str__(self):
        return f"{self.project} @ {self.date:%Y-%m-%d %H:%M}"







def validate_str_list(value):
    if not isinstance(value, list) or not all(
        isinstance(v, str) and v.strip() for v in value
    ):
        raise ValidationError("Must be a list of non-empty strings.")


def validate_str_dict(value):
    if not isinstance(value, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items()
    ):
        raise ValidationError("Must be an object of string keys and string values.")


class DeployConfig(models.Model):
    """How to deploy a template. Exactly one per template."""

    template = models.OneToOneField(
        Template, on_delete=models.CASCADE, related_name="deploy_config"
    )
    requires_database = models.BooleanField(default=False, help_text="Require a MySQL connection for the project.")
    runtime_version = models.CharField(max_length=20, blank=True)  # "8.3", "3.12", "20"
    document_root = models.CharField(
        max_length=255, blank=True,
        help_text='Folder inside the project served by the domain ("public" for Laravel).',
    )
    entry_point = models.CharField(
        max_length=255, blank=True,
        help_text='Python/Node apps: "passenger_wsgi.py", "server.js"...',
    )
    required_files = models.JSONField(
        default=list, blank=True, validators=[validate_str_list],
        help_text='Files that must exist in the source, e.g. ["artisan", "composer.json"].',
    )
    install_commands = models.JSONField(default=list, blank=True, validators=[validate_str_list])
    build_commands = models.JSONField(default=list, blank=True, validators=[validate_str_list])
    post_deploy_commands = models.JSONField(default=list, blank=True, validators=[validate_str_list])
    env_defaults = models.JSONField(default=dict, blank=True, validators=[validate_str_dict])
    writable_paths = models.JSONField(default=list, blank=True, validators=[validate_str_list])
    health_check_path = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"Deploy config for {self.template}"

    def clean(self):
        root = PurePosixPath(self.document_root or ".")
        if root.is_absolute() or ".." in root.parts:
            raise ValidationError({"document_root": "Must be a relative path without '..'."})

    def snapshot(self):
        """Frozen copy stored on each Deployment."""
        return {
            "requires_database": self.requires_database,
            "runtime_version": self.runtime_version,
            "document_root": self.document_root,
            "entry_point": self.entry_point,
            "required_files": self.required_files,
            "install_commands": self.install_commands,
            "build_commands": self.build_commands,
            "post_deploy_commands": self.post_deploy_commands,
            "env_defaults": self.env_defaults,
            "writable_paths": self.writable_paths,
            "health_check_path": self.health_check_path,
        }



def _new_token():
    return secrets.token_urlsafe(24)


class Domain(models.Model):
    class Kind(models.TextChoices):
        ADDON = "addon", "Addon domain"
        SUBDOMAIN = "subdomain", "Subdomain"

    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting DNS verification"
        PROVISIONING = "provisioning", "Provisioning"
        ACTIVE = "active", "Active"
        FAILED = "failed", "Failed"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="domains"
    )
    project = models.ForeignKey(
        Project, on_delete=models.SET_NULL, null=True, blank=True, related_name="domains"
    )
    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="subdomains"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.ADDON)
    name = models.CharField(max_length=253, unique=True)
    docroot = models.CharField(max_length=255)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING)
    verification_token = models.CharField(max_length=64, default=_new_token, editable=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class DomainConfig(models.Model):
    """Per-domain settings, applied at deploy time (see domain_config.py)."""

    class WWW(models.TextChoices):
        KEEP = "keep", "Keep as requested"
        TO_WWW = "to_www", "Redirect to www"
        TO_ROOT = "to_root", "Redirect www to root"

    domain = models.OneToOneField(Domain, on_delete=models.CASCADE, related_name="config")
    force_https = models.BooleanField(default=True)
    www_redirect = models.CharField(max_length=10, choices=WWW.choices, default=WWW.KEEP)
    redirect_url = models.URLField(max_length=500, blank=True)  # send everything elsewhere
    php_version = models.CharField(max_length=10, blank=True)

    def __str__(self):
        return f"Config for {self.domain}"
