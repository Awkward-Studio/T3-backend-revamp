from django.contrib import admin

from .models import WhatsAppAccount, WhatsAppMessage


@admin.register(WhatsAppAccount)
class WhatsAppAccountAdmin(admin.ModelAdmin):
    list_display = (
        "display_phone_number",
        "verified_name",
        "waba_id",
        "is_on_biz_app",
        "active",
        "updated_at",
    )
    readonly_fields = ("encrypted_access_token", "created_at", "updated_at")
    search_fields = ("display_phone_number", "verified_name", "waba_id")


@admin.register(WhatsAppMessage)
class WhatsAppMessageAdmin(admin.ModelAdmin):
    list_display = ("wamid", "direction", "contact_phone", "status", "created_at")
    search_fields = ("wamid", "contact_phone")
    list_filter = ("direction", "status")
