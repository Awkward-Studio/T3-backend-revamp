import uuid

from django.conf import settings
from django.db import models

from .crypto import decrypt_token, encrypt_token


class WhatsAppAccount(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business_id = models.CharField(max_length=64, blank=True)
    waba_id = models.CharField(max_length=64, unique=True)
    phone_number_id = models.CharField(max_length=64, unique=True)
    display_phone_number = models.CharField(max_length=64, blank=True)
    verified_name = models.CharField(max_length=255, blank=True)
    quality_rating = models.CharField(max_length=32, blank=True)
    platform_type = models.CharField(max_length=32, blank=True)
    is_on_biz_app = models.BooleanField(default=False)
    encrypted_access_token = models.TextField(editable=False)
    token_expires_at = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=True)
    connected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="connected_whatsapp_accounts",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return self.display_phone_number or self.phone_number_id

    def set_access_token(self, token):
        self.encrypted_access_token = encrypt_token(token)

    def get_access_token(self):
        return decrypt_token(self.encrypted_access_token)


class WhatsAppMessage(models.Model):
    class Direction(models.TextChoices):
        INBOUND = "inbound", "Inbound"
        OUTBOUND = "outbound", "Outbound"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(
        WhatsAppAccount,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    wamid = models.CharField(max_length=255, unique=True)
    direction = models.CharField(max_length=16, choices=Direction.choices)
    contact_phone = models.CharField(max_length=32, blank=True)
    message_type = models.CharField(max_length=32, blank=True)
    template_name = models.CharField(max_length=512, blank=True)
    status = models.CharField(max_length=32, default="accepted")
    status_timestamp = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=32, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["account", "-created_at"],
                name="wa_msg_account_created_idx",
            )
        ]

    def __str__(self):
        return self.wamid
