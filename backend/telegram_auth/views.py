"""Session endpoints: Telegram login, rotating refresh, logout."""

from typing import Any, cast

from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)
from rest_framework_simplejwt.views import TokenRefreshView

from accounts.models import User
from accounts.serializers import UserSerializer, shop_summary
from core.errors import AuthExpired, NotFound
from telegram_auth.serializers import (
    AuthMethodsSerializer,
    AuthResponseSerializer,
    OkSerializer,
    TelegramAuthSerializer,
)
from telegram_auth.services import AuthSession, authenticate_dev, authenticate_telegram


def _auth_payload(session: AuthSession) -> dict[str, Any]:
    return {
        "access": session.access,
        "refresh": session.refresh,
        "user": UserSerializer(session.user).data,
        "shop": shop_summary(session.membership) if session.membership else None,
        "onboarding_required": session.membership is None,
    }


class TelegramAuthView(APIView):
    """Exchange verified Telegram ``initData`` for a JWT pair."""

    authentication_classes = []  # noqa: RUF012
    permission_classes = [AllowAny]  # noqa: RUF012
    throttle_classes = [ScopedRateThrottle]  # noqa: RUF012
    throttle_scope = "auth"

    @extend_schema(request=TelegramAuthSerializer, responses=AuthResponseSerializer)
    def post(self, request: Request) -> Response:
        serializer = TelegramAuthSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session = authenticate_telegram(serializer.validated_data["init_data"])
        return Response({"data": _auth_payload(session)})


class AuthMethodsView(APIView):
    """Public flags telling the login screen which sign-in methods are available."""

    authentication_classes = []  # noqa: RUF012
    permission_classes = [AllowAny]  # noqa: RUF012

    @extend_schema(responses=AuthMethodsSerializer)
    def get(self, request: Request) -> Response:
        return Response(
            {
                "data": {
                    "telegram": True,
                    "dev_login_enabled": bool(settings.DEV_LOGIN_ENABLED),
                }
            }
        )


class DevAuthView(APIView):
    """Passwordless local-development login; returns 404 unless explicitly enabled."""

    authentication_classes = []  # noqa: RUF012
    permission_classes = [AllowAny]  # noqa: RUF012
    throttle_classes = [ScopedRateThrottle]  # noqa: RUF012
    throttle_scope = "auth"

    @extend_schema(exclude=True)
    def post(self, request: Request) -> Response:
        if not settings.DEV_LOGIN_ENABLED:
            raise NotFound()
        session = authenticate_dev()
        return Response({"data": _auth_payload(session)})


class RefreshView(TokenRefreshView):
    """Rotating refresh. A reused (blacklisted) token means the session is gone.

    ``TokenRefreshView`` already disables authentication and permissions; only the
    refresh token in the body is accepted.
    """

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        try:
            response = super().post(request, *args, **kwargs)
        except (TokenError, InvalidToken) as exc:
            raise AuthExpired() from exc
        return Response({"data": response.data}, status=response.status_code)


class LogoutView(APIView):
    """Revoke every outstanding refresh token for the caller.

    v0.1 has one device per user, so this is the whole token family. When multi-device
    lands, the family id will be added to the token claims.
    """

    @extend_schema(request=None, responses=OkSerializer)
    def post(self, request: Request) -> Response:
        user = cast(User, request.user)
        for token in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=token)
        return Response({"data": {"ok": True}})
