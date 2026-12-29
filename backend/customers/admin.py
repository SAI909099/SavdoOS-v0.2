"""Django admin for customer inspection."""

from django.contrib import admin

from customers.models import Customer


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "shop", "is_archived", "created_at")
    list_filter = ("is_archived",)
    search_fields = ("name", "phone")
    readonly_fields = ("created_at", "updated_at")
