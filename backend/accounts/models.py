"""Identity: Telegram users and their shop memberships.

A user exists once per Telegram account (``telegram_id`` unique). In v0.1 the model
supports one shop per user (BR-TEN-05); the ``memberships`` join table already allows
many, so employee accounts can land in v1.3 without touching financial tables.
"""

from typing import Any, ClassVar

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models

from core.models import TimeStampedModel


class Language(models.TextChoices):
    UZ = "uz", "O'zbekcha"
    RU = "ru", "Русский"


class Role(models.TextChoices):
    OWNER = "owner", "Egasi"
    MANAGER = "manager", "Menejer"
    CASHIER = "cashier", "Kassir"


class UserManager(BaseUserManager["User"]):
    """Creation helpers. Telegram users get an unusable password by default."""

    use_in_migrations = True

    def _create_user(
        self,
        telegram_id: int | None,
        password: str | None,
        **extra_fields: Any,
    ) -> "User":
        if telegram_id is None:
            raise ValueError("telegram_id kiritilishi shart")
        user = self.model(telegram_id=telegram_id, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(
        self,
        telegram_id: int | None,
        password: str | None = None,
        **extra_fields: Any,
    ) -> "User":
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(telegram_id, password, **extra_fields)

    def create_superuser(
        self,
        telegram_id: int | None,
        password: str | None = None,
        **extra_fields: Any,
    ) -> "User":
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields["is_staff"] is not True:
            raise ValueError("Superuser is_staff=True bo'lishi kerak")
        if extra_fields["is_superuser"] is not True:
            raise ValueError("Superuser is_superuser=True bo'lishi kerak")
        return self._create_user(telegram_id, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin, TimeStampedModel):
    """Telegram-first account. Password login is only used by Django admin."""

    telegram_id = models.BigIntegerField(unique=True, null=True, blank=True)
    phone = models.CharField(max_length=13, blank=True, default="")
    first_name = models.CharField(max_length=150, blank=True, default="")
    last_name = models.CharField(max_length=150, blank=True, default="")
    language = models.CharField(
        max_length=2,
        choices=Language.choices,
        default=Language.UZ,
    )
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = "telegram_id"
    REQUIRED_FIELDS: ClassVar[list[str]] = []

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Foydalanuvchi"
        verbose_name_plural = "Foydalanuvchilar"

    def __str__(self) -> str:
        return self.get_full_name() or str(self.telegram_id or self.pk)

    def get_full_name(self) -> str:
        return " ".join(part for part in (self.first_name, self.last_name) if part)


class Membership(TimeStampedModel):
    """Links a user to a shop with a role. Unique per (shop, user)."""

    shop = models.ForeignKey(
        "shops.Shop",
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    role = models.CharField(max_length=16, choices=Role.choices)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "A'zolik"
        verbose_name_plural = "A'zoliklar"
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["shop", "user"],
                name="uq_memberships_shop_user",
            ),
            models.CheckConstraint(
                condition=models.Q(role__in=Role.values),
                name="ck_memberships_role",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["user", "is_active"], name="ix_memberships_user_active"),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.shop} ({self.get_role_display()})"
