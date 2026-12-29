"""Customers: buyer profiles and derived debt (BR-CUS-01..04)."""

from typing import ClassVar

from django.db import models
from django.db.models import Q

from core.models import TimeStampedModel


class Customer(TimeStampedModel):
    """A buyer profile owned by one shop. Archive only; history is never deleted."""

    shop = models.ForeignKey("shops.Shop", on_delete=models.CASCADE, related_name="customers")
    name = models.CharField(max_length=150)
    # Customers who press Start in the customer bot have no phone until they share
    # contact; blank phones are allowed and excluded from the uniqueness constraint.
    phone = models.CharField(max_length=13, blank=True, default="")
    note = models.TextField(blank=True, default="")
    is_archived = models.BooleanField(default=False)
    telegram_id = models.BigIntegerField(null=True, blank=True)
    telegram_username = models.CharField(max_length=64, blank=True, default="")
    telegram_linked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "customers"
        ordering = ("name", "id")
        verbose_name = "Mijoz"
        verbose_name_plural = "Mijozlar"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["shop", "phone"],
                condition=~Q(phone=""),
                name="uq_customers_shop_phone",
            ),
            models.UniqueConstraint(
                fields=["shop", "telegram_id"],
                condition=Q(telegram_id__isnull=False),
                name="uq_customers_shop_telegram",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["shop", "is_archived"], name="ix_customers_shop_archived"),
        ]

    @property
    def is_telegram_linked(self) -> bool:
        return self.telegram_id is not None

    def __str__(self) -> str:
        contact = self.phone or (
            f"@{self.telegram_username}" if self.telegram_username else "Telegram"
        )
        return f"{self.name} ({contact})"
