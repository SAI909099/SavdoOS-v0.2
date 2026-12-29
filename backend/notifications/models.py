"""Customer bot event log and outbox records.

Rows are written by the customer bot when a customer presses Start, shares a
contact, or when a sale receipt is sent. The web app reads them so the shop sees
Telegram activity live.
"""

from typing import ClassVar

from django.db import models

from core.models import TimeStampedModel


class CustomerBotEvent(TimeStampedModel):
    class Kind(models.TextChoices):
        START = "start", "Start"
        CONTACT = "contact", "Kontakt"
        RECEIPT = "receipt", "Kvitansiya"

    class Status(models.TextChoices):
        RECEIVED = "received", "Qabul qilindi"
        LINKED = "linked", "Ulandi"
        SENT = "sent", "Yuborildi"
        FAILED = "failed", "Xato"

    shop = models.ForeignKey(
        "shops.Shop",
        on_delete=models.CASCADE,
        related_name="customer_bot_events",
    )
    customer = models.ForeignKey(
        "customers.Customer",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bot_events",
    )
    sale = models.ForeignKey(
        "sales.Sale",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="bot_events",
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.RECEIVED,
    )
    telegram_id = models.BigIntegerField(null=True, blank=True)
    telegram_username = models.CharField(max_length=64, blank=True, default="")
    telegram_name = models.CharField(max_length=200, blank=True, default="")
    sale_number = models.CharField(max_length=50, blank=True, default="")
    message = models.TextField(blank=True, default="")
    error = models.TextField(blank=True, default="")

    class Meta:
        db_table = "customer_bot_events"
        ordering = ("-created_at", "-id")
        verbose_name = "Mijoz bot hodisasi"
        verbose_name_plural = "Mijoz bot hodisalari"
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=["shop", "-created_at"],
                name="ix_cb_events_shop_created",
            ),
            models.Index(
                fields=["telegram_id", "-created_at"],
                name="ix_cb_events_telegram_created",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} ({self.status}) {self.telegram_id or ''}".strip()
