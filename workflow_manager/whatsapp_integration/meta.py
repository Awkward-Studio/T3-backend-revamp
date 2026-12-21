import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class MetaAPIError(RuntimeError):
    def __init__(self, message, *, status_code=502, code=None, trace_id=None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.trace_id = trace_id


def graph_version():
    value = (os.getenv("META_GRAPH_API_VERSION") or "v27.0").strip()
    if not value.startswith("v"):
        value = f"v{value}"
    return value


def _decode_response(response):
    raw = response.read()
    return json.loads(raw.decode("utf-8")) if raw else {}


def graph_request(method, path, *, access_token=None, params=None, body=None):
    query = dict(params or {})
    if access_token:
        query["access_token"] = access_token
    url = f"https://graph.facebook.com/{graph_version()}/{path.lstrip('/')}"
    if query:
        url = f"{url}?{urlencode(query)}"

    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urlopen(request, timeout=20) as response:
            return _decode_response(response)
    except HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except (ValueError, UnicodeError):
            payload = {}
        error = payload.get("error") if isinstance(payload, dict) else {}
        if not isinstance(error, dict):
            error = {}
        raise MetaAPIError(
            error.get("message") or "Meta rejected the WhatsApp request",
            status_code=exc.code,
            code=error.get("code"),
            trace_id=error.get("fbtrace_id"),
        ) from exc
    except (URLError, TimeoutError) as exc:
        raise MetaAPIError("Could not reach Meta Graph API", status_code=502) from exc


def exchange_embedded_signup_code(code):
    app_id = (os.getenv("META_APP_ID") or "").strip()
    app_secret = (os.getenv("META_APP_SECRET") or "").strip()
    if not app_id or not app_secret:
        raise MetaAPIError(
            "META_APP_ID and META_APP_SECRET are not configured on the backend",
            status_code=503,
        )
    return graph_request(
        "GET",
        "oauth/access_token",
        params={"client_id": app_id, "client_secret": app_secret, "code": code},
    )


def refresh_system_user_token(access_token):
    app_id = (os.getenv("META_APP_ID") or "").strip()
    app_secret = (os.getenv("META_APP_SECRET") or "").strip()
    if not app_id or not app_secret:
        raise MetaAPIError(
            "META_APP_ID and META_APP_SECRET are not configured on the backend",
            status_code=503,
        )
    return graph_request(
        "GET",
        "oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": app_id,
            "client_secret": app_secret,
            "set_token_expires_in_60_days": "true",
            "fb_exchange_token": access_token,
        },
    )
