import hashlib
import hmac
import json
import os
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from users.models import Role, RoleName

from .models import WhatsAppAccount, WhatsAppMessage


class WhatsAppIntegrationTests(TestCase):
    def setUp(self):
        role = Role.objects.create(name=RoleName.ADMIN)
        self.user = get_user_model().objects.create_user(
            username="admin@example.com",
            email="admin@example.com",
            password="test-password",
        )
        self.user.roles.add(role)
        self.account = WhatsAppAccount(
            waba_id="123456789",
            phone_number_id="987654321",
            active=True,
        )
        self.account.set_access_token("secret-business-token")
        self.account.save()

    def test_admin_can_read_redacted_connection(self):
        self.client.force_login(self.user)
        response = self.client.get("/api/compat/whatsapp/connect/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["configured"])
        self.assertEqual(response.json()["account"]["wabaId"], "123456789")
        self.assertNotContains(response, "secret-business-token")

    @patch.dict(os.environ, {"META_APP_SECRET": "webhook-secret"})
    def test_status_webhook_updates_outbound_message(self):
        message = WhatsAppMessage.objects.create(
            account=self.account,
            wamid="wamid.test",
            direction=WhatsAppMessage.Direction.OUTBOUND,
            status="accepted",
        )
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": "987654321"},
                                "statuses": [
                                    {
                                        "id": "wamid.test",
                                        "status": "read",
                                        "timestamp": "1760000000",
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        }
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        signature = "sha256=" + hmac.new(b"webhook-secret", body, hashlib.sha256).hexdigest()
        response = self.client.generic(
            "POST",
            "/api/compat/whatsapp/webhook/",
            body,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=signature,
        )
        self.assertEqual(response.status_code, 200)
        message.refresh_from_db()
        self.assertEqual(message.status, "read")
