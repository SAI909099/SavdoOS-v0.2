"""Authentication orchestration: verified Telegram identity → local user → JWT."""

from dataclasses import dataclass

from django.conf import settings
from django.db import transaction
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import Language, Membership, Role, User
from accounts.services import active_membership
from telegram_auth.initdata import TelegramUser, verify_init_data

DEFAULT_DEV_TELEGRAM_ID = 900_000_001


@dataclass(frozen=True)
class AuthSession:
    user: User
    access: str
    refresh: str
    membership: Membership | None


def authenticate_telegram(init_data: str) -> AuthSession:
    telegram_user = verify_init_data(init_data, bot_token=settings.TELEGRAM_BOT_TOKEN)
    return _session_for_user(_upsert_user(telegram_user))


def _session_for_user(user: User) -> AuthSession:
    refresh = RefreshToken.for_user(user)
    return AuthSession(
        user=user,
        access=str(refresh.access_token),
        refresh=str(refresh),
        membership=active_membership(user),
    )


@transaction.atomic
def authenticate_dev() -> AuthSession:
    """Return a local development session without Telegram.

    A configured ``DEV_LOGIN_TELEGRAM_ID`` wins. Otherwise reuse the first active
    owner so local work sees the existing shop and data; on a fresh database create
    a local user who goes through normal onboarding.
    """
    configured_id = settings.DEV_LOGIN_TELEGRAM_ID
    if configured_id:
        user = User.objects.filter(telegram_id=configured_id).first()
        if user is None:
            user = User.objects.create_user(
                telegram_id=configured_id,
                first_name="Lokal",
                last_name="Foydalanuvchi",
            )
        return _session_for_user(user)

    owner_membership = (
        Membership.objects.filter(
            role=Role.OWNER,
            is_active=True,
            user__is_active=True,
        )
        .select_related("user")
        .order_by("created_at")
        .first()
    )
    if owner_membership is not None:
        return _session_for_user(owner_membership.user)

    user = User.objects.filter(telegram_id=DEFAULT_DEV_TELEGRAM_ID).first()
    if user is None:
        user = User.objects.create_user(
            telegram_id=DEFAULT_DEV_TELEGRAM_ID,
            first_name="Lokal",
            last_name="Foydalanuvchi",
        )
    return _session_for_user(user)


def _upsert_user(telegram_user: TelegramUser) -> User:
    user, created = User.objects.get_or_create(
        telegram_id=telegram_user.id,
        defaults={
            "first_name": telegram_user.first_name,
            "last_name": telegram_user.last_name,
            "language": _language(telegram_user.language_code),
        },
    )
    if created:
        return user

    updates: list[str] = []
    if user.first_name != telegram_user.first_name:
        user.first_name = telegram_user.first_name
        updates.append("first_name")
    if user.last_name != telegram_user.last_name:
        user.last_name = telegram_user.last_name
        updates.append("last_name")
    if updates:
        user.save(update_fields=updates)
    return user


def _language(language_code: str) -> str:
    return Language.RU if language_code.lower().startswith("ru") else Language.UZ
