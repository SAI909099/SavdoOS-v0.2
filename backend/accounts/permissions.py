"""Role-based permissions (docs/SECURITY.md section 2).

Permission checks live in services, never only in views. In v0.1 the owner is the
only role exposed and receives every permission; other roles start with none and are
filled in when employee accounts land (v1.3).
"""

from accounts.models import Membership, Role, User
from core.errors import PermissionDenied
from shops.models import Shop

SALE_CUSTOM_PRICE = "sale.custom_price"
SALE_DISCOUNT_ANY = "sale.discount_any"
STOCK_ADJUST = "stock.adjust"
PAYMENT_REVERSE = "payment.reverse"
REFUND_CREATE = "refund.create"
PRODUCT_MANAGE = "product.manage"
SHOP_SETTINGS = "shop.settings"

ALL_PERMISSIONS: frozenset[str] = frozenset(
    {
        SALE_CUSTOM_PRICE,
        SALE_DISCOUNT_ANY,
        STOCK_ADJUST,
        PAYMENT_REVERSE,
        REFUND_CREATE,
        PRODUCT_MANAGE,
        SHOP_SETTINGS,
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    Role.OWNER: ALL_PERMISSIONS,
}


def has_permission(user: User, shop: Shop, permission: str) -> bool:
    membership = Membership.objects.filter(user=user, shop=shop, is_active=True).first()
    if membership is None:
        return False
    return permission in ROLE_PERMISSIONS.get(membership.role, frozenset())


def require_permission(user: User, shop: Shop, permission: str) -> None:
    if not has_permission(user, shop, permission):
        raise PermissionDenied(
            "Bu amal uchun ruxsat yo'q",
            details={"permission": permission},
        )
