"""``/me``: who am I and which shop am I working in."""

from typing import cast

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.serializers import MeSerializer, UserSerializer, shop_summary
from accounts.services import active_membership


class MeView(APIView):
    @extend_schema(responses=MeSerializer)
    def get(self, request: Request) -> Response:
        user = cast(User, request.user)
        membership = active_membership(user)
        return Response(
            {
                "data": {
                    "user": UserSerializer(user).data,
                    "shop": shop_summary(membership) if membership else None,
                    "onboarding_required": membership is None,
                }
            }
        )
