# Generated manually for the WhatsApp integration.
import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True

    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(
            name="WhatsAppAccount",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("business_id", models.CharField(blank=True, max_length=64)),
                ("waba_id", models.CharField(max_length=64, unique=True)),
                ("phone_number_id", models.CharField(max_length=64, unique=True)),
                ("display_phone_number", models.CharField(blank=True, max_length=64)),
                ("verified_name", models.CharField(blank=True, max_length=255)),
                ("quality_rating", models.CharField(blank=True, max_length=32)),
                ("platform_type", models.CharField(blank=True, max_length=32)),
                ("is_on_biz_app", models.BooleanField(default=False)),
                ("encrypted_access_token", models.TextField(editable=False)),
                ("token_expires_at", models.DateTimeField(blank=True, null=True)),
                ("active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("connected_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="connected_whatsapp_accounts", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-updated_at"]},
        ),
        migrations.CreateModel(
            name="WhatsAppMessage",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("wamid", models.CharField(max_length=255, unique=True)),
                ("direction", models.CharField(choices=[("inbound", "Inbound"), ("outbound", "Outbound")], max_length=16)),
                ("contact_phone", models.CharField(blank=True, max_length=32)),
                ("message_type", models.CharField(blank=True, max_length=32)),
                ("template_name", models.CharField(blank=True, max_length=512)),
                ("status", models.CharField(default="accepted", max_length=32)),
                ("status_timestamp", models.DateTimeField(blank=True, null=True)),
                ("error_code", models.CharField(blank=True, max_length=32)),
                ("error_message", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="messages", to="whatsapp_integration.whatsappaccount")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddIndex(
            model_name="whatsappmessage",
            index=models.Index(fields=["account", "-created_at"], name="wa_msg_account_created_idx"),
        ),
    ]
