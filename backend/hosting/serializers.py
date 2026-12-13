import zipfile
from pathlib import PurePosixPath

from django.db import transaction
from rest_framework import serializers

from .exceptions import CPanelValidationError
from .models import DeployConfig, Deployment, Domain, Item, Project, Technology, Template, TemplateCategory
from .services.domains import normalize_docroot
from .services.git_source import GIT_BRANCH, GitSyncError, git_sync_report, github_url
from .services.project_domains import platform_domain
from .services.subdomains import LABEL_RE

MAX_ARCHIVE_SIZE = 100 * 1024 * 1024  # 100 MB


class ItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = Item
        fields = ["id", "title", "description", "created_at"]
        read_only_fields = ["id", "created_at"]


class SubdomainCreateSerializer(serializers.Serializer):
    label = serializers.RegexField(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$", max_length=63)
    rootdomain = serializers.CharField(max_length=253, required=False)
    docroot = serializers.CharField(max_length=4096, required=False)

    def to_internal_value(self, data):
        if isinstance(data, dict):
            data = data.copy()
            for key in ("label", "rootdomain"):
                if isinstance(data.get(key), str):
                    data[key] = data[key].strip().lower()
        return super().to_internal_value(data)

    def validate_rootdomain(self, value):
        from .services.domains import DOMAIN_RE
        if not DOMAIN_RE.fullmatch(value):
            raise serializers.ValidationError("Invalid root domain.")
        return value

    def validate(self, attrs):
        if "rootdomain" in attrs and len(attrs["label"] + "." + attrs["rootdomain"]) > 253:
            raise serializers.ValidationError("Subdomain name exceeds 253 characters.")
        return attrs

    def validate_docroot(self, value):
        return validate_subdomain_docroot(value)


def validate_subdomain_docroot(value):
    from .exceptions import CPanelValidationError
    from .services.domains import normalize_docroot
    try:
        return normalize_docroot(value)
    except CPanelValidationError as exc:
        raise serializers.ValidationError(str(exc)) from exc


class SubdomainDocrootSerializer(serializers.Serializer):
    docroot = serializers.CharField(max_length=4096)

    def validate_docroot(self, value):
        return validate_subdomain_docroot(value)


class SubdomainListSerializer(serializers.Serializer):
    include_addon_system = serializers.BooleanField(required=False, default=False)


class DomainCreateSerializer(serializers.Serializer):
    domain = serializers.CharField(max_length=253)
    docroot = serializers.CharField(max_length=4096, required=False)
    subdomain = serializers.RegexField(r"^[a-zA-Z0-9_-]+$", max_length=63, required=False)
    ftp_user = serializers.CharField(max_length=64, required=False)
    ftp_password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)
    method = serializers.ChoiceField(choices=["api", "form"], default="api")

    def validate_domain(self, value):
        from .services.domains import DOMAIN_RE
        value = value.strip().lower()
        if not DOMAIN_RE.fullmatch(value):
            raise serializers.ValidationError("Invalid domain name.")
        return value

    def validate_docroot(self, value):
        return validate_subdomain_docroot(value)

    def validate(self, attrs):
        if bool(attrs.get("ftp_user")) != bool(attrs.get("ftp_password")):
            raise serializers.ValidationError("Provide both FTP user and password or neither.")
        return attrs



class TemplateCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TemplateCategory
        fields = ["id", "name", "description", "icon"]


class TechnologySerializer(serializers.ModelSerializer):
    class Meta:
        model = Technology
        fields = ["id", "name", "description"]


class TemplateSourceConfigSerializer(serializers.ModelSerializer):
    required_files = serializers.ListField(
        child=serializers.CharField(max_length=255), max_length=100, required=False,
    )

    class Meta:
        model = DeployConfig
        fields = ["document_root", "required_files"]

    def validate_document_root(self, value):
        self.validate_relative_path(value or ".")
        return value

    def validate_required_files(self, paths):
        for path in paths:
            self.validate_relative_path(path)
        return paths

    @staticmethod
    def validate_relative_path(value):
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or "\\" in value or ":" in value:
            raise serializers.ValidationError("Use a relative path inside the project.")


class TemplateSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    technology_name = serializers.CharField(source="technology.name", read_only=True)
    deploy_config = TemplateSourceConfigSerializer(required=False)

    class Meta:
        model = Template
        fields = [
            "id",
            "category",
            "category_name",
            "technology",
            "technology_name",
            "name",
            "icon",
            "description",
            "deploy_config",
        ]

    @transaction.atomic
    def create(self, validated_data):
        config = validated_data.pop("deploy_config", None)
        template = super().create(validated_data)
        if config is not None:
            DeployConfig.objects.create(template=template, **config)
        return template

    @transaction.atomic
    def update(self, instance, validated_data):
        config = validated_data.pop("deploy_config", None)
        template = super().update(instance, validated_data)
        if config is not None:
            template.deploy_config, _ = DeployConfig.objects.update_or_create(
                template=template, defaults=config,
            )
        return template



def _check_archive(archive, required_files):
    if archive.size > MAX_ARCHIVE_SIZE:
        raise serializers.ValidationError("Archive is larger than 100 MB.")
    if not zipfile.is_zipfile(archive):
        raise serializers.ValidationError("Not a valid .zip file.")
    archive.seek(0)
    with zipfile.ZipFile(archive) as zf:
        names = zf.namelist()
    archive.seek(0)

    for name in names:  # zip-slip protection
        parts = PurePosixPath(name).parts
        if name.startswith("/") or ".." in parts:
            raise serializers.ValidationError("Archive contains unsafe paths.")

    present = set()
    for name in names:
        parts = PurePosixPath(name).parts
        present.add("/".join(parts))
        present.add("/".join(parts[1:]))  # allow one wrapping folder
    missing = [f for f in required_files if f not in present]
    if missing:
        raise serializers.ValidationError(
            f"Missing files required by this template: {', '.join(missing)}."
        )


class ProjectSerializer(serializers.ModelSerializer):
    technology_name = serializers.CharField(source="technology.name", read_only=True)
    template_name = serializers.CharField(source="template.name", read_only=True)
    git_sync = serializers.SerializerMethodField()
    default_subdomain = serializers.RegexField(
        LABEL_RE, max_length=63, required=False, write_only=True,
        error_messages={"invalid": "Use letters, numbers and hyphens for the subdomain."},
    )
    default_domain_status = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id", "name", "slug", "owner", "technology", "technology_name",
            "template", "template_name",
            "source_type", "source_archive", "git_url", "git_branch", "git_sync",
            "domain", "docroot", "default_subdomain", "default_domain_status", "status", "created_at", "updated_at",
        ]
        read_only_fields = ["slug", "owner", "domain", "docroot", "status", "created_at", "updated_at"]
        extra_kwargs = {"template": {"required": True, "allow_null": False}}

    def get_git_sync(self, project):
        if project.source_type != Project.Source.GIT:
            return None
        return git_sync_report(project, getattr(project, "_git_sync_result", None))

    def get_default_domain_status(self, project):
        if project.domain:
            return next((domain.status for domain in project.domains.all() if domain.name == project.domain), None)
        return None

    def validate_name(self, value):
        owner_id = self.instance.owner_id if self.instance else self.context["request"].user.pk
        projects = Project.objects.filter(owner_id=owner_id, name=value)
        if self.instance:
            projects = projects.exclude(pk=self.instance.pk)
        if projects.exists():
            raise serializers.ValidationError("You already have a project with this name.")
        return value

    def validate(self, attrs):
        label = attrs.get("default_subdomain")
        if label:
            root = platform_domain()
            if self.instance or not root:
                raise serializers.ValidationError({"default_subdomain": "A default domain cannot be selected here."})
            name = f"{label}.{root}"
            if len(name) > 253 or Domain.objects.filter(name=name).exists():
                raise serializers.ValidationError({"default_subdomain": "Choose another subdomain."})
        if self.instance and not (attrs.keys() & {"template", "technology", "source_type", "source_archive", "git_url", "git_branch"}):
            return attrs

        def get(key):
            return attrs.get(key, getattr(self.instance, key, None))

        template = get("template")
        if template and get("technology") != template.technology:
            raise serializers.ValidationError({"technology": "Use the technology from the selected template."})
        config = getattr(template, "deploy_config", None)
        if config is None:
            raise serializers.ValidationError(
                {"template": "This template has no deploy configuration yet."}
            )
        if label:
            public_root = PurePosixPath(config.document_root)
            try:
                if public_root.is_absolute() or len(config.document_root) > 150:
                    raise CPanelValidationError("Invalid project document root.")
                normalize_docroot(str(PurePosixPath("published") / public_root))
            except CPanelValidationError as exc:
                raise serializers.ValidationError({"template": "This template needs a valid document root."}) from exc

        source_type = get("source_type")
        if source_type == Project.Source.GIT:
            if not get("git_url"):
                raise serializers.ValidationError({"git_url": "Required for Git imports."})
            try:
                attrs["git_url"] = github_url(get("git_url"))
            except GitSyncError as exc:
                raise serializers.ValidationError({
                    "git_url": "Enter an HTTPS URL for a public GitHub repository."
                }) from exc
            branch = get("git_branch") or "main"
            if not GIT_BRANCH.fullmatch(branch):
                raise serializers.ValidationError({"git_branch": "Invalid branch name."})
            attrs["git_branch"] = branch
            attrs["source_archive"] = None
        else:
            archive = attrs.get("source_archive")
            if archive is None and not (self.instance and self.instance.source_archive):
                raise serializers.ValidationError({"source_archive": "Upload a .zip file."})
            if archive is not None:
                _check_archive(archive, config.required_files)
            attrs["git_url"] = ""
        return attrs


class DeploymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Deployment
        fields = ["id", "project", "status", "logs", "source_ref", "config_snapshot", "date"]
        read_only_fields = ["status", "logs", "source_ref", "config_snapshot", "date"]

    def validate_project(self, project):
        user = self.context["request"].user
        if project.owner_id != user.id and not user.is_staff:
            raise serializers.ValidationError("Project not found.")
        if not hasattr(project.template, "deploy_config"):
            raise serializers.ValidationError("The project's template has no deploy configuration.")
        return project
