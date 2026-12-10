"""JSON contracts for the DNS administration API."""
from rest_framework import serializers

from .exceptions import CPanelValidationError
from .services.zone_editor import (
    DEFAULT_TTL, SUPPORTED_TYPES, _check_name, normalize_data,
)


class RecordDataField(serializers.Field):
    def to_internal_value(self, value):
        if isinstance(value, str):
            return value
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            return value
        raise serializers.ValidationError("Expected a string or a list of strings.")

    def to_representation(self, value):
        return value


def checked(call, *args):
    try:
        return call(*args)
    except CPanelValidationError as exc:
        raise serializers.ValidationError(str(exc)) from exc


class RecordSpecSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=254)
    type = serializers.ChoiceField(choices=sorted(SUPPORTED_TYPES))
    data = RecordDataField()
    ttl = serializers.IntegerField(min_value=1, max_value=2147483647, default=DEFAULT_TTL)

    def validate(self, attrs):
        zone = self.context["zone"]
        checked(_check_name, attrs["name"], zone)
        checked(normalize_data, attrs["type"], attrs["data"], zone)
        return attrs


class RecordSnapshotSerializer(serializers.Serializer):
    zone = serializers.CharField(max_length=253)
    line_index = serializers.IntegerField(min_value=0)
    name = serializers.CharField(max_length=254)
    type = serializers.RegexField(r"^[A-Z][A-Z0-9]*$", max_length=16)
    ttl = serializers.IntegerField(min_value=0, max_value=2147483647)
    data = serializers.ListField(child=serializers.CharField(trim_whitespace=False, allow_blank=True))

    def validate(self, attrs):
        if attrs["zone"] != self.context["zone"]:
            raise serializers.ValidationError("Record zone must match the URL zone.")
        return attrs


class RecordEditSerializer(serializers.Serializer):
    record = RecordSnapshotSerializer()
    name = serializers.CharField(max_length=254, required=False)
    data = RecordDataField(required=False)
    ttl = serializers.IntegerField(min_value=1, max_value=2147483647, required=False)

    def validate(self, attrs):
        if not any(key in attrs for key in ("name", "data", "ttl")):
            raise serializers.ValidationError("Provide name, data or ttl to edit.")
        zone = self.context["zone"]
        if "name" in attrs:
            checked(_check_name, attrs["name"], zone)
        if "data" in attrs:
            checked(normalize_data, attrs["record"]["type"], attrs["data"], zone)
        return attrs


class RecordDeleteSerializer(serializers.Serializer):
    record = RecordSnapshotSerializer()
    force = serializers.BooleanField(default=False)


class BulkEditSerializer(serializers.Serializer):
    add = RecordSpecSerializer(many=True, required=False, default=list, max_length=500)
    edit = RecordEditSerializer(many=True, required=False, default=list, max_length=500)
    remove = RecordSnapshotSerializer(many=True, required=False, default=list, max_length=500)
    force = serializers.BooleanField(default=False)

    def validate(self, attrs):
        if not (attrs["add"] or attrs["edit"] or attrs["remove"]):
            raise serializers.ValidationError("Nothing to do.")
        indexes = [r["record"]["line_index"] for r in attrs["edit"]] + [r["line_index"] for r in attrs["remove"]]
        if len(indexes) != len(set(indexes)):
            raise serializers.ValidationError("A record may be edited or removed only once per request.")
        return attrs


class MailPolicySerializer(serializers.Serializer):
    value = serializers.CharField(trim_whitespace=False)
    ttl = serializers.IntegerField(min_value=1, max_value=2147483647, default=DEFAULT_TTL)

    def validate_value(self, value):
        prefix = "v=spf1" if self.context["policy"] == "spf" else "v=DMARC1"
        if not value.startswith(prefix):
            raise serializers.ValidationError(f"Value must start with {prefix!r}.")
        return value


class RecordFilterSerializer(serializers.Serializer):
    type = serializers.RegexField(r"^[A-Z][A-Z0-9]*$", max_length=16, required=False)
    name = serializers.CharField(max_length=254, required=False)
