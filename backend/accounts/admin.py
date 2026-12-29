"""Admin registrations.

The Django admin is an internal inspection tool for the pilot, not a product surface.
Every user-facing flow lives in the API.
"""

from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import ReadOnlyPasswordHashField

from accounts.models import Membership, User
from shops.models import Location, Shop


class AdminUserChangeForm(forms.ModelForm):
    password = ReadOnlyPasswordHashField(label="Parol")

    class Meta:
        model = User
        fields = (
            "telegram_id",
            "password",
            "phone",
            "first_name",
            "last_name",
            "language",
            "is_active",
            "is_staff",
            "is_superuser",
            "groups",
            "user_permissions",
        )


class AdminUserCreationForm(forms.ModelForm):
    password1 = forms.CharField(label="Parol", widget=forms.PasswordInput, required=False)
    password2 = forms.CharField(
        label="Parolni tasdiqlang", widget=forms.PasswordInput, required=False
    )

    class Meta:
        model = User
        fields = ("telegram_id", "first_name", "last_name", "phone", "language")

    def clean(self) -> dict:
        cleaned = super().clean() or {}
        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")
        if password1 != password2:
            raise forms.ValidationError("Parollar mos kelmadi")
        return cleaned

    def save(self, commit: bool = True) -> User:
        user = super().save(commit=False)
        password = self.cleaned_data.get("password1")
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        if commit:
            user.save()
            self.save_m2m()
        return user


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    form = AdminUserChangeForm
    add_form = AdminUserCreationForm

    list_display = ("telegram_id", "first_name", "last_name", "phone", "is_active", "is_staff")
    list_filter = ("is_active", "is_staff", "is_superuser", "language")
    search_fields = ("telegram_id", "phone", "first_name", "last_name")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at", "last_login")
    filter_horizontal = ("groups", "user_permissions")

    fieldsets = (
        (None, {"fields": ("telegram_id", "password")}),
        ("Shaxsiy ma'lumotlar", {"fields": ("first_name", "last_name", "phone", "language")}),
        (
            "Ruxsatlar",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Sanalar", {"fields": ("last_login", "created_at", "updated_at")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("telegram_id", "first_name", "last_name", "phone"),
            },
        ),
        (
            "Parol",
            {
                "classes": ("wide",),
                "fields": ("password1", "password2"),
                "description": "Bo'sh qoldirilsa, foydalanuvchi faqat Telegram orqali kiradi.",
            },
        ),
    )


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "currency", "is_active", "created_at")
    list_filter = ("is_active", "currency")
    search_fields = ("name", "owner__first_name", "owner__last_name", "owner__phone")
    autocomplete_fields = ("owner",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ("name", "shop", "is_default")
    list_filter = ("is_default",)
    search_fields = ("name", "shop__name")
    autocomplete_fields = ("shop",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "shop", "role", "is_active", "created_at")
    list_filter = ("role", "is_active")
    search_fields = ("user__first_name", "user__last_name", "shop__name")
    autocomplete_fields = ("user", "shop")
    readonly_fields = ("created_at", "updated_at")
