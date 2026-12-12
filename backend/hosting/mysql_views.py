"""Staff administration of the shared cPanel MySQL account."""
from dataclasses import asdict

from rest_framework import serializers, status
from rest_framework.response import Response

from .exceptions import CPanelError
from .services import MySQLService
from .views import SubdomainAdminView, _client, _error_response


class MySQLCreateSerializer(serializers.Serializer):
    name = serializers.RegexField(r"^[A-Za-z0-9_]+$", max_length=64)
    user = serializers.RegexField(r"^[A-Za-z0-9_]+$", max_length=64, required=False)
    password = serializers.CharField(trim_whitespace=False, write_only=True, required=False)


class MySQLDatabasesView(SubdomainAdminView):
    def get(self, request):
        unavailable = self.configured()
        if unavailable is not None:
            return unavailable
        try:
            with _client() as client:
                databases = MySQLService(client).list_databases()
        except CPanelError as exc:
            return _error_response(exc)
        response = Response({"count": len(databases), "results": [asdict(db) for db in databases]})
        response["Cache-Control"] = "no-store"
        return response

    def post(self, request):
        serializer = MySQLCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        unavailable = self.configured()
        if unavailable is not None:
            return unavailable
        try:
            with _client() as client:
                created = MySQLService(client).create_database_with_user(**serializer.validated_data)
        except CPanelError as exc:
            return _error_response(exc)
        response = Response(asdict(created), status=status.HTTP_201_CREATED)
        response["Cache-Control"] = "no-store, private"
        return response
