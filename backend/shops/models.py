"""Tenant root: a shop and its stock locations.

Every business table carries ``shop_id`` (BR-TEN-01). Locations exist from day one
with a single default row, so multi-location arrives later without a schema rewrite.
"""

from typing import ClassVar

from django.conf import settings
from django.db import models

from core.models import TimeStampedModel


class Shop(TimeStampedModel):
    name = models.CharField(max_length=120)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="owned_shops",
    )
    currency = models.CharField(max_length=3, default="UZS")
    timezone = models.CharField(max_length=64, default="Asia/Tashkent")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Do'kon"
        verbose_name_plural = "Do'konlar"
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["owner"], name="ix_shops_owner"),
        ]

    def __str__(self) -> str:
        return self.name


class Location(TimeStampedModel):
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="locations")
    name = models.CharField(max_length=80)
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ("-is_default", "name")
        verbose_name = "Ombor"
        verbose_name_plural = "Omborlar"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["shop", "name"],
                name="uq_locations_shop_name",
            ),
            models.UniqueConstraint(
                fields=["shop"],
                condition=models.Q(is_default=True),
                name="uq_locations_one_default_per_shop",
            ),
        ]

    def __str__(self) -> str:
        return self.name
