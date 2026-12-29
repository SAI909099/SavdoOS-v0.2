"""Shared membership lookups. Shop resolution always starts here, never from input."""

from typing import cast

from accounts.models import Membership, User
from core.errors import NotFound
from shops.models import Shop


def active_membership(user: User) -> Membership | None:
    """The user's active membership with its shop loaded, or ``None`` (onboarding)."""
    return (
        Membership.objects.filter(user=user, is_active=True)
        .select_related("shop")
        .order_by("created_at")
        .first()
    )


def require_membership(user: User) -> Membership:
    """Active membership or 404 — the caller has no tenant yet or no access."""
    membership = active_membership(user)
    if membership is None:
        raise NotFound("Do'kon topilmadi")
    return membership


def require_shop(user: User) -> Shop:
    return cast(Shop, require_membership(user).shop)
