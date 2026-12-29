"""User and membership model contract."""

import pytest
from django.db import IntegrityError, transaction

from accounts.models import Membership, Role, User
from tests.factories import make_membership, make_user

pytestmark = pytest.mark.django_db


def test_create_user_sets_unusable_password() -> None:
    user = User.objects.create_user(telegram_id=123)

    assert not user.has_usable_password()
    assert user.is_active


def test_create_user_requires_telegram_id() -> None:
    with pytest.raises(ValueError, match="telegram_id"):
        User.objects.create_user(telegram_id=None)


def test_telegram_id_is_unique() -> None:
    make_user(telegram_id=777)

    with pytest.raises(IntegrityError), transaction.atomic():
        make_user(telegram_id=777)


def test_create_superuser_sets_flags_and_password() -> None:
    user = User.objects.create_superuser(telegram_id=999, password="secret-pass")

    assert user.is_staff
    assert user.is_superuser
    assert user.has_usable_password()


def test_membership_is_unique_per_shop_and_user() -> None:
    membership = make_membership()

    with pytest.raises(IntegrityError), transaction.atomic():
        make_membership(shop=membership.shop, user=membership.user)


def test_membership_role_is_constrained() -> None:
    membership = make_membership()

    with pytest.raises(IntegrityError), transaction.atomic():
        Membership.objects.filter(pk=membership.pk).update(role="admin")


def test_membership_related_names() -> None:
    membership = make_membership()

    assert membership.role == Role.CASHIER
    assert membership in membership.user.memberships.all()
    assert membership in membership.shop.memberships.all()


def test_user_str_prefers_full_name() -> None:
    user = make_user(first_name="Ali", last_name="Valiyev")

    assert str(user) == "Ali Valiyev"
