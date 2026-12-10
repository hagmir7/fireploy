from rest_framework import serializers

from .models import Item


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
