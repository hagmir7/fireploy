"""Staff-only endpoints for the configured shared cPanel DNS account."""
from dataclasses import asdict

from django.http import HttpResponse
from rest_framework import serializers, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAdminUser

from .exceptions import CPanelError
from .services import DnsRecord, RecordEdit, RecordSpec, ZoneEditorService
from .services.domains import DOMAIN_RE
from .views import SubdomainAdminView, _client, _error_response
from .zone_serializers import (
    BulkEditSerializer, MailPolicySerializer, RecordDeleteSerializer,
    RecordEditSerializer, RecordFilterSerializer, RecordSpecSerializer,
)
from rest_framework.response import Response


def snapshot(data):
    return DnsRecord(**{**data, "data": tuple(data["data"])})


def record_json(record):
    return {**asdict(record), "label": record.label, "value": record.value}


def collection(records):
    return {"count": len(records), "results": [record_json(r) for r in records]}


class ZoneAdminView(SubdomainAdminView):
    authentication_classes = [SessionAuthentication]
    # permission_classes = [IsAdminUser]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if "zone" in kwargs:
            zone = kwargs["zone"].strip().lower().rstrip(".")
            if not DOMAIN_RE.fullmatch(zone):
                raise serializers.ValidationError({"zone": "Invalid zone name."})
            self.zone = zone

    def validated(self, serializer_class, data, **context):
        serializer = serializer_class(data=data, context={"zone": self.zone, **context})
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def execute(self, operation, *, created=False, empty=False, export=False):
        unavailable = self.configured()
        if unavailable is not None:
            return unavailable
        try:
            with _client() as client:
                result = operation(ZoneEditorService(client))
        except CPanelError as exc:
            return _error_response(exc)
        if export:
            response = HttpResponse(result, content_type="text/plain; charset=utf-8")
            response["Content-Disposition"] = f'attachment; filename="{self.zone}.zone"'
            return response
        if empty:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(result, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class ZoneListView(ZoneAdminView):
    def get(self, request):
        def run(dns):
            zones = dns.list_zones()
            return {"count": len(zones), "results": zones}
        return self.execute(run)


class ZoneRecordsView(ZoneAdminView):
    def get(self, request, zone):
        filters = request.query_params.copy()
        if "type" in filters:
            filters["type"] = filters["type"].upper()
        data = self.validated(RecordFilterSerializer, filters)
        return self.execute(lambda dns: collection(dns.list_records(self.zone, **data)))

    def post(self, request, zone):
        data = self.validated(RecordSpecSerializer, request.data)
        return self.execute(lambda dns: record_json(dns.add_record(self.zone, **data)), created=True)


class ZoneRecordView(ZoneAdminView):
    def payload(self, serializer, request, line_index):
        data = self.validated(serializer, request.data)
        record = snapshot(data.pop("record"))
        if record.line_index != line_index:
            raise serializers.ValidationError({"record": "line_index must match the URL."})
        return record, data

    def patch(self, request, zone, line_index):
        record, data = self.payload(RecordEditSerializer, request, line_index)
        return self.execute(lambda dns: record_json(dns.update_record(record, **data)))

    def delete(self, request, zone, line_index):
        record, data = self.payload(RecordDeleteSerializer, request, line_index)
        return self.execute(lambda dns: dns.delete_record(record, **data), empty=True)


class ZoneUpsertView(ZoneAdminView):
    def put(self, request, zone):
        data = self.validated(RecordSpecSerializer, request.data)
        return self.execute(lambda dns: record_json(dns.upsert_record(self.zone, **data)))


class ZonePolicyView(ZoneAdminView):
    def put(self, request, zone, policy):
        data = self.validated(MailPolicySerializer, request.data, policy=policy)
        return self.execute(lambda dns: record_json(getattr(dns, "set_" + policy)(self.zone, **data)))


class ZoneExportView(ZoneAdminView):
    def get(self, request, zone):
        return self.execute(lambda dns: dns.export_zone(self.zone), export=True)


class ZoneBulkView(ZoneAdminView):
    def post(self, request, zone):
        data = self.validated(BulkEditSerializer, request.data)
        additions = [RecordSpec(**r) for r in data["add"]]
        edits = [RecordEdit(snapshot(r["record"]), **{k: v for k, v in r.items() if k != "record"}) for r in data["edit"]]
        removals = [snapshot(r) for r in data["remove"]]
        return self.execute(lambda dns: collection(dns.bulk_edit(
            self.zone, add=additions, edit=edits, remove=removals, force=data["force"],
        )))
