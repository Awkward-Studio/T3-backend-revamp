from django.urls import path

from .views import (
    WhatsAppConnectionView,
    WhatsAppMessagesView,
    WhatsAppTemplatesView,
    WhatsAppWebhookView,
)

urlpatterns = [
    path("", WhatsAppConnectionView.as_view(), name="whatsapp-connection"),
    path("connect/", WhatsAppConnectionView.as_view(), name="whatsapp-connect"),
    path("messages/", WhatsAppMessagesView.as_view(), name="whatsapp-messages"),
    path("templates/", WhatsAppTemplatesView.as_view(), name="whatsapp-templates"),
    path("webhook/", WhatsAppWebhookView.as_view(), name="whatsapp-webhook"),
]
