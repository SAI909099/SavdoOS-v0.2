"""Django admin for support tables. Audit rows are append-only (read-only)."""

from django.contrib import admin

from core.models import AuditLog, DocumentCounter


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("action", "entity", "entity_id", "actor", "shop", "created_at")
    list_filter = ("action", "entity")
    search_fields = ("action", "entity")
    readonly_fields = (
        "shop",
        "actor",
        "action",
        "entity",
        "entity_id",
        "before",
        "after",
        "created_at",
    )

    def has_add_permission(self, request: object) -> bool:
        return False

    def has_change_permission(self, request: object, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: object, obj: object = None) -> bool:
        return False


@admin.register(DocumentCounter)
class DocumentCounterAdmin(admin.ModelAdmin):
    list_display = ("shop", "doc_type", "year", "next_value")
    readonly_fields = ("shop", "doc_type", "year", "next_value")
