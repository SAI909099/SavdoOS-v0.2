"""Run the customer-facing Telegram bot with long polling."""

import logging
import time
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from notifications import telegram_api
from notifications.customer_bot import process_update
from notifications.telegram_api import TelegramApiError

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Mijozlar uchun Telegram botni long polling rejimida ishga tushirish."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--once",
            action="store_true",
            help="Process pending updates once and exit (default poll timeout 0).",
        )
        parser.add_argument(
            "--poll-timeout",
            type=int,
            default=None,
            help="Long-poll timeout in seconds (default 25, or 0 with --once).",
        )
        parser.add_argument(
            "--no-delete-webhook",
            action="store_true",
            help="Do not call deleteWebhook before polling.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not (settings.CUSTOMER_BOT_TOKEN or "").strip():
            raise CommandError("CUSTOMER_BOT_TOKEN sozlanmagan")
        once = bool(options["once"])
        poll_timeout = (
            int(options["poll_timeout"])
            if options["poll_timeout"] is not None
            else (0 if once else 25)
        )
        poll_timeout = max(0, poll_timeout)

        if not options["no_delete_webhook"]:
            try:
                telegram_api.delete_webhook()
            except TelegramApiError as exc:
                raise CommandError(f"deleteWebhook bajarilmadi: {exc.message}") from None

        username = (settings.CUSTOMER_BOT_USERNAME or "").strip() or "noma'lum"
        self.stdout.write(f"Mijoz boti ishga tushdi (username={username}, polling)")
        offset: int | None = None

        try:
            while True:
                try:
                    updates = telegram_api.get_updates(offset=offset, timeout=poll_timeout)
                except TelegramApiError as exc:
                    self.stderr.write(f"getUpdates xatosi: {exc.message}")
                    if once:
                        break
                    time.sleep(3)
                    continue

                for update in updates:
                    update_id = update.get("update_id")
                    if isinstance(update_id, int) and not isinstance(update_id, bool):
                        offset = update_id + 1
                    try:
                        process_update(update)
                    except Exception as exc:
                        logger.warning(
                            "customer_bot_update_failed update_id=%s error_type=%s",
                            update_id,
                            type(exc).__name__,
                        )
                if once:
                    break
        except KeyboardInterrupt:
            self.stdout.write("Mijoz boti to'xtatildi")
            return
        self.stdout.write("Mijoz boti to'xtadi")
