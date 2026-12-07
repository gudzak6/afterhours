"""Require a Supabase sign-in when this API is hosted.

Local development leaves SUPABASE_URL empty, and the API stays open on this computer.
The role comes from the profiles table, read with the caller's own token.
"""

from __future__ import annotations

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import Request as HttpRequest
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings

_ATHLETE_IN_PATH = re.compile(r"^/api/(?:athletes|portal)/(\d+)(?:/|$)")
_TIMEOUT_SECONDS = 8


def service_configured(settings: Settings) -> bool:
    return bool(settings.supabase_url.strip() and settings.supabase_publishable_key.strip())


def gate(request: HttpRequest) -> JSONResponse | None:
    """Return a denial, or None when the request may continue."""
    settings = get_settings()
    if not service_configured(settings) or request.url.path == "/api/health":
        return None
    token = _bearer(request)
    if token is None:
        return _deny(401, "sign_in_required", "Sign in to use the coaching service.")
    account = lookup_account(settings, token)
    if account is None:
        return _deny(401, "sign_in_required", "Sign in again to use the coaching service.")
    allowed = allowed_athlete_ids(settings, token, account["id"], account["role"])
    reason = binding_error(
        account["role"],
        request.url.path,
        allowed_ids=allowed,
        query_athlete_id=_query_athlete_id(request),
    )
    if reason is None:
        return None
    return _deny(403, reason, "This account cannot use that part of the service.")


def binding_error(
    role: str,
    path: str,
    *,
    allowed_ids: set[int],
    query_athlete_id: int | None,
) -> str | None:
    """Coach access comes from an existing profile role. Athlete access is limited to that athlete's ids."""
    if role not in {"coach", "athlete"}:
        return "unknown_role"
    requested = _requested_athlete_id(path, query_athlete_id)
    if role == "athlete":
        if path == "/api/portal/join":
            return None
        if requested is None or requested not in allowed_ids:
            return "athlete_scope"
        return None
    if requested is not None and requested not in allowed_ids:
        return "athlete_scope"
    return None


def lookup_account(settings: Settings, token: str) -> dict | None:
    """Read the signed-in user and profile role. A failed lookup is not a signed-in account."""
    base = settings.supabase_url.strip().rstrip("/")
    key = settings.supabase_publishable_key.strip()
    user = _json(f"{base}/auth/v1/user", token, key)
    if not isinstance(user, dict):
        return None
    user_id = user.get("id")
    email = user.get("email")
    if not isinstance(user_id, str) or not isinstance(email, str) or not email.strip():
        return None
    rows = _json(f"{base}/rest/v1/profiles?id=eq.{user_id}&select=role,email", token, key)
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return None
    role = rows[0].get("role")
    if role not in {"coach", "athlete"}:
        return None
    return {"id": user_id, "role": role, "email": email.strip()}


def allowed_athlete_ids(settings: Settings, token: str, user_id: str, role: str) -> set[int]:
    """Ids this signed-in user may open. A coach sees athletes assigned to that profile."""
    base = settings.supabase_url.strip().rstrip("/")
    key = settings.supabase_publishable_key.strip()
    column = "coach_id" if role == "coach" else "user_id"
    rows = _json(f"{base}/rest/v1/athletes?{column}=eq.{user_id}&select=id,local_id", token, key)
    if not isinstance(rows, list):
        return set()
    allowed: set[int] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        for field in ("id", "local_id"):
            value = row.get(field)
            if isinstance(value, int) and not isinstance(value, bool) and value > 0:
                allowed.add(value)
    return allowed


def _requested_athlete_id(path: str, query_athlete_id: int | None) -> int | None:
    match = _ATHLETE_IN_PATH.match(path)
    if match is not None:
        return int(match.group(1))
    return query_athlete_id


def _query_athlete_id(request: HttpRequest) -> int | None:
    raw = request.query_params.get("athlete_id")
    if raw is None or not raw.isdigit():
        return None
    value = int(raw)
    return value if value > 0 else None


def _bearer(request: HttpRequest) -> str | None:
    header = request.headers.get("authorization") or ""
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


def _json(url: str, token: str, api_key: str):
    request = Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "apikey": api_key,
            "Accept": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, UnicodeError):
        return None


def _deny(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": {"code": code, "message": message}})
