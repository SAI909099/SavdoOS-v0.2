"""Cross-tenant seed suite.

These are the queries M2 will repeat for every endpoint: a legitimate shop filter must
never return another tenant's row, and a lookup that includes the wrong shop must miss
with 404 semantics (BR-TEN-02/03).
"""

import pytest

from accounts.models import Membership, Role
from tests.factories import make_membership, make_shop, make_user

pytestmark = pytest.mark.django_db


def test_shop_filter_cannot_see_another_shop() -> None:
    shop_a = make_shop()
    membership_b = make_membership()

    assert list(Membership.objects.filter(shop=shop_a)) == []

    with pytest.raises(Membership.DoesNotExist):
        Membership.objects.get(shop=shop_a, pk=membership_b.pk)


def test_membership_resolves_role_per_shop() -> None:
    owner = make_user()
    shop = make_shop(owner=owner)
    make_membership(shop=shop, user=owner, role=Role.OWNER)

    membership = Membership.objects.get(user=owner, shop=shop)

    assert membership.role == Role.OWNER


def test_model_supports_many_shops_per_user() -> None:
    """v0.1 enforces one shop in the onboarding service, not in the schema."""
    user = make_user()
    make_membership(user=user)
    make_membership(user=user)

    assert user.memberships.count() == 2
