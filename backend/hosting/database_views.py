import re
import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .database_credentials import encrypt_password
from .exceptions import CPanelError
from .models import UserDatabase
from .services import MySQLService
from .views import _client


class UserDatabaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserDatabase
        fields = ["id", "label", "kind", "host", "port", "name", "username"]
        read_only_fields = fields


class DatabaseInput(serializers.Serializer):
    label = serializers.CharField(max_length=100)
    kind = serializers.ChoiceField(choices=UserDatabase.Kind.choices)
    host = serializers.CharField(max_length=253, required=False)
    port = serializers.IntegerField(min_value=1, max_value=65535, default=3306)
    name = serializers.CharField(max_length=64, required=False)
    username = serializers.CharField(max_length=128, required=False)
    password = serializers.CharField(max_length=255, trim_whitespace=False, write_only=True, required=False)

    def validate(self, data):
        if data["kind"] == UserDatabase.Kind.EXTERNAL:
            for key in ("host", "name", "username", "password"):
                value = data.get(key)
                if not value or any(c in value for c in "\r\n\0"):
                    raise serializers.ValidationError({key: "Enter a valid connection value."})
            if not re.fullmatch(r"[A-Za-z0-9_.:-]+", data["host"]):
                raise serializers.ValidationError({"host": "Enter a hostname or IP address."})
        elif any(key in data for key in ("host", "name", "username", "password")):
            raise serializers.ValidationError("Fireploy generates the managed database connection.")
        return data


class UserDatabasesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        rows = UserDatabase.objects.filter(owner=request.user)
        return Response({"results": UserDatabaseSerializer(rows, many=True).data})

    def post(self, request):
        serializer = DatabaseInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            with transaction.atomic():
                get_user_model().objects.select_for_update().get(pk=request.user.pk)
                if UserDatabase.objects.filter(owner=request.user, label=values["label"]).exists():
                    raise serializers.ValidationError({"label": "A database with this label already exists."})
                if values["kind"] == UserDatabase.Kind.MANAGED:
                    if not settings.CPANEL_USERNAME or not settings.CPANEL_PASSWORD:
                        return Response({"detail": "Managed databases are unavailable."}, status=503)
                    with _client() as client:
                        service = MySQLService(client)
                        created = service.create_database_with_user("fp_" + secrets.token_hex(5))
                        try:
                            database = self.save(request.user, values, created.host, created.port,
                                                 created.database, created.user, created.password)
                        except Exception:
                            service._rollback(created.database, created.user)
                            raise
                else:
                    database = self.save(request.user, values, values["host"], values["port"],
                                         values["name"], values["username"], values["password"])
        except CPanelError:
            return Response({"detail": "Could not create the managed MySQL database."}, status=502)
        except IntegrityError as exc:
            raise serializers.ValidationError({"label": "A database with this label already exists."}) from exc
        response = Response(UserDatabaseSerializer(database).data, status=status.HTTP_201_CREATED)
        response["Cache-Control"] = "private, no-store"
        return response

    @staticmethod
    def save(owner, values, host, port, name, username, password):
        return UserDatabase.objects.create(
            owner=owner, label=values["label"], kind=values["kind"], host=host, port=port,
            name=name, username=username, encrypted_password=encrypt_password(password),
        )
