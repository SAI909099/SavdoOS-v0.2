"""Builders for DB-backed tests.

Plain functions instead of factory classes: they are typed as the model they return,
so mypy checks the test call sites like production code.
"""

import itertools
from typing import Any

from accounts.models import Membership, Role, User
from shops.models import Location, Shop

_counter = itertools.count(1)


def make_user(
    *,
    telegram_id: int | None = None,
    first_name: str = "Ali",
    last_name: str = "Valiyev",
    **overrides: Any,
) -> User:
    return User.objects.create_user(
        telegram_id=telegram_id if telegram_id is not None else 900_000_000 + next(_counter),
        first_name=first_name,
        last_name=last_name,
        **overrides,
    )


def make_shop(*, owner: User | None = None, name: str | None = None) -> Shop:
    return Shop.objects.create(
        name=name if name is not None else f"Test do'kon {next(_counter)}",
        owner=owner or make_user(),
    )


def make_location(
    *,
    shop: Shop | None = None,
    name: str | None = None,
    is_default: bool = False,
) -> Location:
    return Location.objects.create(
        shop=shop or make_shop(),
        name=name if name is not None else f"Ombor {next(_counter)}",
        is_default=is_default,
    )


def make_membership(
    *,
    shop: Shop | None = None,
    user: User | None = None,
    role: str = Role.CASHIER,
    is_active: bool = True,
) -> Membership:
    return Membership.objects.create(
        shop=shop or make_shop(),
        user=user or make_user(),
        role=role,
        is_active=is_active,
    )
