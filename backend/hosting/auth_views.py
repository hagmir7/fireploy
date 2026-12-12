from django.conf import settings
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response


@never_cache
@require_GET
def auth_options(request):
    return JsonResponse({
        "csrfToken": get_token(request),
        "providers": {
            name: bool(config.get("APPS"))
            for name, config in settings.SOCIALACCOUNT_PROVIDERS.items()
        },
    })


@never_cache
@api_view(["GET"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def profile(request):
    return Response({"id": request.user.pk, "email": request.user.email, "is_staff": request.user.is_staff})
