"""Shop, location and onboarding service contract."""

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from accounts.models import Role
from core.errors import Conflict, ValidationError
from shops.services.create_shop import DEFAULT_LOCATION_NAME, create_shop_with_owner
from tests.factories import make_location, make_shop, make_user

pytestmark = pytest.mark.django_db


def test_create_shop_with_owner_sets_up_tenant() -> None:
    owner = make_user()

    shop = create_shop_with_owner(owner=owner, name="  Baraka Savdo  ")

    assert shop.name == "Baraka Savdo"
    assert shop.owner == owner
    assert shop.currency == "UZS"
    assert shop.timezone == "Asia/Tashkent"

    location = shop.locations.get()
    assert location.name == DEFAULT_LOCATION_NAME
    assert location.is_default

    membership = shop.memberships.get()
    assert membership.user == owner
    assert membership.role == Role.OWNER
    assert membership.is_active


def test_create_shop_rejects_blank_name() -> None:
    with pytest.raises(ValidationError):
        create_shop_with_owner(owner=make_user(), name="   ")


def test_one_shop_per_user_in_v01() -> None:
    owner = make_user()
    create_shop_with_owner(owner=owner, name="Birinchi")

    with pytest.raises(Conflict) as exc_info:
        create_shop_with_owner(owner=owner, name="Ikkinchi")

    assert exc_info.value.code == "shop_already_owned"
    assert owner.owned_shops.count() == 1


def test_location_name_is_unique_per_shop() -> None:
    location = make_location(name="Ombor")

    with pytest.raises(IntegrityError), transaction.atomic():
        make_location(shop=location.shop, name="Ombor")


def test_only_one_default_location_per_shop() -> None:
    location = make_location(is_default=True)

    with pytest.raises(IntegrityError), transaction.atomic():
        make_location(shop=location.shop, is_default=True)


def test_shop_owner_cannot_be_deleted_while_shop_exists() -> None:
    shop = make_shop()

    with pytest.raises(ProtectedError), transaction.atomic():
        shop.owner.delete()
