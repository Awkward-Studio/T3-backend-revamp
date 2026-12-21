import hashlib
import hmac
import json
import os
from datetime import timedelta, timezone as datetime_timezone

from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import permissions, status
from rest_framework.authentication import BasicAuthentication
from rest_framework.response import Response
from rest_framework.views import APIView
from users.models import RoleName
from workflow_manager.compat_views import CsrfExemptSessionAuthentication

from .meta import (
    MetaAPIError,
    exchange_embedded_signup_code,
    graph_request,
    graph_version,
    refresh_system_user_token,
)
from .models import WhatsAppAccount, WhatsAppMessage


def _is_admin(request):
    return request.user.is_authenticated and request.user.has_role(RoleName.ADMIN)


def _admin_forbidden(request):
    if _is_admin(request):
        return None
    return Response({"error": "Administrator access is required"}, status=403)


def _active_account():
    return WhatsAppAccount.objects.filter(active=True).order_by("-updated_at").first()


def _access_token(account):
    token = account.get_access_token()
    if not account.token_expires_at:
        return token
    if account.token_expires_at > timezone.now() + timedelta(days=14):
        return token
    refreshed = refresh_system_user_token(token)
    refreshed_token = str(refreshed.get("access_token") or "").strip()
    if not refreshed_token:
        raise MetaAPIError("Meta returned no refreshed access token", status_code=502)
    expires_in = refreshed.get("expires_in")
    account.set_access_token(refreshed_token)
    account.token_expires_at = (
        timezone.now() + timedelta(seconds=expires_in)
        if isinstance(expires_in, (int, float)) and expires_in > 0
        else None
    )
    account.save(update_fields=["encrypted_access_token", "token_expires_at", "updated_at"])
    return refreshed_token


def _account_payload(account):
    if not account:
        return {
            "configured": False,
            "missing": ["connected WhatsApp account"],
            "graphVersion": graph_version(),
            "account": None,
        }
    return {
        "configured": True,
        "missing": [],
        "graphVersion": graph_version(),
        "account": {
            "id": str(account.id),
            "businessId": account.business_id,
            "wabaId": account.waba_id,
            "phoneNumberId": account.phone_number_id,
            "displayPhoneNumber": account.display_phone_number,
            "verifiedName": account.verified_name,
            "qualityRating": account.quality_rating,
            "platformType": account.platform_type,
            "isOnBizApp": account.is_on_biz_app,
            "tokenExpiresAt": account.token_expires_at.isoformat()
            if account.token_expires_at
            else None,
            "connectedAt": account.updated_at.isoformat(),
        },
    }


def _meta_error_response(exc):
    return Response(
        {
            "error": str(exc),
            "code": exc.code,
            "traceId": exc.trace_id,
        },
        status=exc.status_code if 400 <= exc.status_code < 600 else 502,
    )


class AdminWhatsAppAPIView(APIView):
    authentication_classes = [CsrfExemptSessionAuthentication, BasicAuthentication]
    permission_classes = [permissions.IsAuthenticated]


class WhatsAppConnectionView(AdminWhatsAppAPIView):
    def get(self, request):
        forbidden = _admin_forbidden(request)
        if forbidden:
            return forbidden
        return Response(_account_payload(_active_account()))

    def post(self, request):
        forbidden = _admin_forbidden(request)
        if forbidden:
            return forbidden

        code = str(request.data.get("code") or "").strip()
        waba_id = str(request.data.get("wabaId") or "").strip()
        phone_number_id = str(request.data.get("phoneNumberId") or "").strip()
        business_id = str(request.data.get("businessId") or "").strip()
        if not code or not waba_id.isdigit() or not phone_number_id.isdigit():
            return Response(
                {"error": "Embedded Signup did not return the required account IDs"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            token_payload = exchange_embedded_signup_code(code)
            access_token = str(token_payload.get("access_token") or "").strip()
            if not access_token:
                raise MetaAPIError("Meta returned no access token", status_code=502)

            phone = graph_request(
                "GET",
                phone_number_id,
                access_token=access_token,
                params={
                    "fields": "id,display_phone_number,verified_name,quality_rating,platform_type,is_on_biz_app"
                },
            )
            graph_request("POST", f"{waba_id}/subscribed_apps", access_token=access_token, body={})
        except MetaAPIError as exc:
            return _meta_error_response(exc)

        expires_in = token_payload.get("expires_in")
        token_expires_at = None
        if isinstance(expires_in, (int, float)) and expires_in > 0:
            token_expires_at = timezone.now() + timedelta(seconds=expires_in)

        WhatsAppAccount.objects.exclude(waba_id=waba_id).update(active=False)
        account, _ = WhatsAppAccount.objects.get_or_create(
            waba_id=waba_id,
            defaults={"phone_number_id": phone_number_id, "encrypted_access_token": ""},
        )
        account.phone_number_id = phone_number_id
        account.business_id = business_id
        account.display_phone_number = str(phone.get("display_phone_number") or "")
        account.verified_name = str(phone.get("verified_name") or "")
        account.quality_rating = str(phone.get("quality_rating") or "")
        account.platform_type = str(phone.get("platform_type") or "")
        account.is_on_biz_app = bool(phone.get("is_on_biz_app"))
        account.token_expires_at = token_expires_at
        account.active = True
        account.connected_by = request.user
        account.set_access_token(access_token)
        account.save()

        return Response(_account_payload(account), status=status.HTTP_201_CREATED)


class WhatsAppMessagesView(AdminWhatsAppAPIView):
    def get(self, request):
        forbidden = _admin_forbidden(request)
        if forbidden:
            return forbidden
        account = _active_account()
        if not account:
            return Response({"error": "Connect a WhatsApp account first"}, status=409)
        rows = account.messages.all()[:100]
        return Response(
            {
                "messages": [
                    {
                        "id": str(row.id),
                        "wamid": row.wamid,
                        "direction": row.direction,
                        "contactPhone": row.contact_phone,
                        "messageType": row.message_type,
                        "templateName": row.template_name,
                        "status": row.status,
                        "statusTimestamp": row.status_timestamp.isoformat()
                        if row.status_timestamp
                        else None,
                        "errorCode": row.error_code,
                        "errorMessage": row.error_message,
                        "createdAt": row.created_at.isoformat(),
                    }
                    for row in rows
                ]
            }
        )

    def post(self, request):
        forbidden = _admin_forbidden(request)
        if forbidden:
            return forbidden
        account = _active_account()
        if not account:
            return Response({"error": "Connect a WhatsApp account first"}, status=409)

        recipient = "".join(ch for ch in str(request.data.get("recipient") or "") if ch.isdigit())
        template_name = str(request.data.get("templateName") or "hello_world").strip()
        language = str(request.data.get("language") or "en_US").strip()
        if not 8 <= len(recipient) <= 15:
            return Response(
                {"error": "Enter a valid WhatsApp number including country code"},
                status=400,
            )

        try:
            result = graph_request(
                "POST",
                f"{account.phone_number_id}/messages",
                access_token=_access_token(account),
                body={
                    "messaging_product": "whatsapp",
                    "to": recipient,
                    "type": "template",
                    "template": {"name": template_name, "language": {"code": language}},
                },
            )
        except MetaAPIError as exc:
            return _meta_error_response(exc)

        messages = result.get("messages") if isinstance(result, dict) else None
        wamid = messages[0].get("id") if isinstance(messages, list) and messages else None
        if not wamid:
            return Response({"error": "Meta returned no message ID"}, status=502)
        WhatsAppMessage.objects.update_or_create(
            wamid=wamid,
            defaults={
                "account": account,
                "direction": WhatsAppMessage.Direction.OUTBOUND,
                "contact_phone": recipient,
                "message_type": "template",
                "template_name": template_name,
                "status": "accepted",
            },
        )
        return Response(
            {
                "success": True,
                "action": "send_message",
                "id": wamid,
                "message": "Message accepted by Meta",
            }
        )


class WhatsAppTemplatesView(AdminWhatsAppAPIView):
    def _account_or_response(self):
        account = _active_account()
        if not account:
            return None, Response({"error": "Connect a WhatsApp account first"}, status=409)
        return account, None

    def get(self, request):
        forbidden = _admin_forbidden(request)
        if forbidden:
            return forbidden
        account, error = self._account_or_response()
        if error:
            return error
        try:
            result = graph_request(
                "GET",
                f"{account.waba_id}/message_templates",
                access_token=_access_token(account),
                params={"fields": "id,name,language,status,category,components", "limit": 100},
            )
        except MetaAPIError as exc:
            return _meta_error_response(exc)
        return Response({"templates": result.get("data", [])})

    def post(self, request):
        forbidden = _admin_forbidden(request)
        if forbidden:
            return forbidden
        account, error = self._account_or_response()
        if error:
            return error
        name = str(request.data.get("name") or "").strip()
        body = str(request.data.get("body") or "").strip()
        language = str(request.data.get("language") or "en_US").strip()
        category = str(request.data.get("category") or "UTILITY").strip().upper()
        if not name or not body:
            return Response({"error": "Template name and body are required"}, status=400)
        try:
            result = graph_request(
                "POST",
                f"{account.waba_id}/message_templates",
                access_token=_access_token(account),
                body={
                    "name": name,
                    "language": language,
                    "category": category,
                    "allow_category_change": True,
                    "components": [{"type": "BODY", "text": body}],
                },
            )
        except MetaAPIError as exc:
            return _meta_error_response(exc)
        return Response(
            {
                "success": True,
                "action": "create_template",
                "id": result.get("id"),
                "status": result.get("status"),
                "category": result.get("category"),
                "message": "Template accepted by Meta",
            },
            status=201,
        )

    def patch(self, request):
        forbidden = _admin_forbidden(request)
        if forbidden:
            return forbidden
        account, error = self._account_or_response()
        if error:
            return error
        template_id = str(request.data.get("id") or "").strip()
        body = str(request.data.get("body") or "").strip()
        if not template_id.isdigit() or not body:
            return Response({"error": "Template ID and body are required"}, status=400)
        try:
            result = graph_request(
                "POST",
                template_id,
                access_token=_access_token(account),
                body={"components": [{"type": "BODY", "text": body}]},
            )
        except MetaAPIError as exc:
            return _meta_error_response(exc)
        return Response({"success": bool(result.get("success", True))})

    def delete(self, request):
        forbidden = _admin_forbidden(request)
        if forbidden:
            return forbidden
        account, error = self._account_or_response()
        if error:
            return error
        name = str(request.data.get("name") or "").strip()
        template_id = str(request.data.get("id") or "").strip()
        if not name:
            return Response({"error": "Template name is required"}, status=400)
        params = {"name": name}
        if template_id:
            params["hsm_id"] = template_id
        try:
            result = graph_request(
                "DELETE",
                f"{account.waba_id}/message_templates",
                access_token=_access_token(account),
                params=params,
            )
        except MetaAPIError as exc:
            return _meta_error_response(exc)
        return Response({"success": bool(result.get("success", True))})


def _timestamp(value):
    try:
        return timezone.datetime.fromtimestamp(int(value), tz=datetime_timezone.utc)
    except (TypeError, ValueError, OverflowError):
        if isinstance(value, str):
            return parse_datetime(value)
        return None


def _process_message_change(value, field):
    metadata = value.get("metadata") if isinstance(value, dict) else {}
    phone_number_id = str((metadata or {}).get("phone_number_id") or "")
    account = WhatsAppAccount.objects.filter(phone_number_id=phone_number_id).first()
    if not account:
        return

    for item in value.get("messages") or []:
        wamid = str(item.get("id") or "")
        if not wamid:
            continue
        outbound_echo = field == "smb_message_echoes"
        WhatsAppMessage.objects.update_or_create(
            wamid=wamid,
            defaults={
                "account": account,
                "direction": WhatsAppMessage.Direction.OUTBOUND
                if outbound_echo
                else WhatsAppMessage.Direction.INBOUND,
                "contact_phone": str(item.get("to" if outbound_echo else "from") or ""),
                "message_type": str(item.get("type") or "unknown"),
                "status": "sent" if outbound_echo else "received",
                "status_timestamp": _timestamp(item.get("timestamp")),
            },
        )

    for item in value.get("statuses") or []:
        wamid = str(item.get("id") or "")
        if not wamid:
            continue
        errors = item.get("errors") or []
        first_error = errors[0] if errors and isinstance(errors[0], dict) else {}
        WhatsAppMessage.objects.filter(wamid=wamid).update(
            status=str(item.get("status") or "unknown"),
            status_timestamp=_timestamp(item.get("timestamp")),
            error_code=str(first_error.get("code") or ""),
            error_message=str(first_error.get("message") or first_error.get("title") or ""),
            updated_at=timezone.now(),
        )


class WhatsAppWebhookView(APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        app_secret = (os.getenv("META_APP_SECRET") or "").strip()
        if not app_secret:
            return Response({"error": "Webhook is not configured"}, status=503)
        raw_body = request.body
        signature = request.headers.get("X-Hub-Signature-256", "")
        expected = "sha256=" + hmac.new(
            app_secret.encode("utf-8"), raw_body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return Response({"error": "Invalid signature"}, status=401)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (ValueError, UnicodeError):
            return Response({"error": "Invalid JSON"}, status=400)

        for entry in payload.get("entry") or []:
            for change in entry.get("changes") or []:
                field = str(change.get("field") or "")
                value = change.get("value") or {}
                if field in {"messages", "smb_message_echoes"}:
                    _process_message_change(value, field)
        return Response({"success": True})
