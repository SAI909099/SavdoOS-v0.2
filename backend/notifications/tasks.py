"""Celery tasks for customer notifications.

Sending happens outside the sale transaction; a Redis/Telegram outage only
degrades notifications and never fails the sale.
"""

import logging

from celery import shared_task
from django.conf import settings

logger = logging.getLogger(__name__)


@shared_task(name="notifications.send_sale_receipt", ignore_result=True)
def send_sale_receipt(sale_id: str) -> str:
    from notifications.customer_bot import send_sale_receipt_for_sale

    return send_sale_receipt_for_sale(sale_id)


def enqueue_sale_receipt(sale_id: str) -> None:
    if not (settings.CUSTOMER_BOT_TOKEN or "").strip():
        return
    try:
        send_sale_receipt.delay(str(sale_id))
    except Exception as exc:
        logger.warning(
            "customer_bot_receipt_enqueue_failed sale_id=%s error_type=%s",
            sale_id,
            type(exc).__name__,
        )
