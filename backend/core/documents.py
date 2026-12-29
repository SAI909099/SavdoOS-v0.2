"""Gap-free document numbering per shop, document type and Tashkent year.

Format: ``S-2026-000123`` (sales), ``P-2026-000045`` (purchases), ``R-2026-000007``
(returns). The counter row is locked with SELECT FOR UPDATE inside the caller's
transaction; a rollback rolls the increment back too (docs/DATABASE.md §6).
"""

from django.db import transaction
from django.utils import timezone

from core.models import DocumentCounter
from shops.models import Shop


@transaction.atomic
def next_document_number(shop: Shop, doc_type: str, prefix: str) -> str:
    year = timezone.localtime(timezone.now()).year
    DocumentCounter.objects.get_or_create(shop=shop, doc_type=doc_type, year=year)
    counter = DocumentCounter.objects.select_for_update().get(
        shop=shop,
        doc_type=doc_type,
        year=year,
    )
    value = counter.next_value
    counter.next_value = value + 1
    counter.save(update_fields=["next_value"])
    return f"{prefix}-{year}-{value:06d}"
