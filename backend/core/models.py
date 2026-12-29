"""Shared abstract models.

Every domain model inherits ``TimeStampedModel`` so ids exist before insert (needed for
offline operation ids and idempotency) and timestamps are always UTC.
"""

import uuid
from typing import Any, ClassVar

from django.conf import settings
from django.db import models


class AppendOnlyError(Exception):
    """Raised when code tries to modify or delete an append-only row."""


class TimeStampedModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ("-created_at",)


class AuditLog(models.Model):
    """Append-only audit trail (BR-HIS-02/03)."""

    shop = models.ForeignKey(
        "shops.Shop",
        on_delete=models.PROTECT,
        related_name="audit_logs",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=100)
    entity = models.CharField(max_length=100)
    entity_id = models.UUIDField()
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_log"
        ordering = ("-created_at", "id")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["shop", "created_at"], name="ix_audit_shop_created"),
        ]
        verbose_name = "Audit yozuvi"
        verbose_name_plural = "Audit yozuvlari"

    def __str__(self) -> str:
        return f"{self.action} {self.entity}:{self.entity_id}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise AppendOnlyError("audit_log is append-only")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise AppendOnlyError("audit_log is append-only")


class DocumentCounter(models.Model):
    """Per-shop, per-document-type, per-year gap-free number source."""

    shop = models.ForeignKey(
        "shops.Shop",
        on_delete=models.CASCADE,
        related_name="document_counters",
    )
    doc_type = models.CharField(max_length=20)
    year = models.PositiveIntegerField()
    next_value = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "document_counters"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["shop", "doc_type", "year"],
                name="uq_document_counters_shop_type_year",
            ),
        ]
        verbose_name = "Hujjat hisoblagichi"
        verbose_name_plural = "Hujjat hisoblagichlari"

    def __str__(self) -> str:
        return f"{self.shop_id} {self.doc_type} {self.year}: {self.next_value}"
