"""Audit trail helper. Every sensitive mutation adds one append-only row (BR-HIS-02)."""

from typing import Any

from accounts.models import User
from core.models import AuditLog
from shops.models import Shop


def log_audit(
    *,
    shop: Shop,
    actor: User | None,
    action: str,
    entity: str,
    entity_id: Any,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> AuditLog:
    return AuditLog.objects.create(
        shop=shop,
        actor=actor,
        action=action,
        entity=entity,
        entity_id=entity_id,
        before=before,
        after=after,
    )
