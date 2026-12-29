"""Shop onboarding.

One call answers "this Telegram user just logged in for the first time": create the
tenant, its default stock location and the owner membership in one transaction.
"""

from django.db import transaction

from accounts.models import Membership, Role, User
from core.errors import Conflict, ValidationError
from shops.models import Location, Shop

DEFAULT_LOCATION_NAME = "Asosiy ombor"


@transaction.atomic
def create_shop_with_owner(
    *,
    owner: User,
    name: str,
    location_name: str = DEFAULT_LOCATION_NAME,
) -> Shop:
    """Create a shop, its default location and the owner's membership.

    BR-TEN-05: in v0.1 one user belongs to one shop.
    """
    clean_name = name.strip()
    if not clean_name:
        raise ValidationError("Do'kon nomi kiritilishi kerak")

    if Membership.objects.filter(user=owner, is_active=True).exists():
        raise Conflict(
            "Bu foydalanuvchi allaqachon do'konga ega",
            code="shop_already_owned",
        )

    shop = Shop.objects.create(name=clean_name, owner=owner)
    Location.objects.create(
        shop=shop,
        name=location_name.strip() or DEFAULT_LOCATION_NAME,
        is_default=True,
    )
    Membership.objects.create(shop=shop, user=owner, role=Role.OWNER)
    return shop
