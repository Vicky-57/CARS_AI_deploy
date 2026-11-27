"""
app/api/v1/endpoints/google_auth.py
────────────────────────────────────────────────────────────────────────
Google OAuth endpoints for Unified Workspace (Drive + Calendar):
  GET  /auth/google/url       → consent URL
  GET  /auth/google/callback  → receive code, store tokens, sync Drive & Calendar
  GET  /auth/google/status    → status, Drive/Calendar access & connected email profile
  POST /auth/google/sync      → manually sync Drive workspace & Google Calendar
────────────────────────────────────────────────────────────────────────
"""
import asyncio
import base64
import json
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import RedirectResponse

from config import settings
from app.services.google_service import (
    build_auth_url,
    exchange_code,
    is_connected,
    get_user_profile,
    check_services_access,
)

logger = logging.getLogger("google_auth")
router = APIRouter(prefix="/auth/google", tags=["Google OAuth"])


def _allowed_frontend_origin(origin: Optional[str]) -> str:
    default_url = getattr(settings, "FRONTEND_URL", "https://car-agents-omega.vercel.app").rstrip("/")
    if not origin:
        return default_url
    clean = origin.strip().rstrip("/")
    if clean == default_url or clean.startswith("http://localhost:") or clean.startswith("http://127.0.0.1:"):
        return clean
    return default_url


def _encode_state(frontend_origin: str) -> str:
    payload = json.dumps({"frontend": frontend_origin}).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii")


def _decode_state_frontend(state: Optional[str]) -> str:
    default_url = getattr(settings, "FRONTEND_URL", "https://car-agents-omega.vercel.app").rstrip("/")
    if not state:
        return default_url
    try:
        padded = state + "=" * (-len(state) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        return _allowed_frontend_origin(data.get("frontend"))
    except Exception:
        return default_url


def _run_workspace_sync() -> dict:
    from app.services.google_calendar_service import sync_portal_meetings_to_google
    from app.services.gdrive_service import sync_drive_workspace

    cal_res = {"connected": False, "synced": 0, "failed": 0}
    drive_res = {"connected": False, "projects_synced": 0}
    try:
        cal_res = sync_portal_meetings_to_google()
    except Exception as e:
        logger.warning(f"Calendar sync warning: {e}")
    try:
        drive_res = sync_drive_workspace()
    except Exception as e:
        logger.warning(f"Drive sync warning: {e}")
    access = check_services_access()
    return {
        "success": True,
        "drive_connected": access["drive_connected"],
        "calendar_connected": access["calendar_connected"],
        "calendar": cal_res,
        "drive": drive_res,
    }


@router.get("/url")
async def google_auth_url(frontend_origin: Optional[str] = Query(None)):
    """Return the unified Google consent URL for Drive + Calendar."""
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(status_code=400, detail="Google OAuth credentials not configured in .env")
    safe_origin = _allowed_frontend_origin(frontend_origin)
    return {"url": build_auth_url(state=_encode_state(safe_origin))}


@router.get("/callback")
async def google_auth_callback(
    code: str = Query(None),
    error: str = Query(None),
    state: Optional[str] = Query(None),
):
    """Handle Google's redirect after consent. Stores tokens and syncs Drive & Calendar."""
    if error:
        raise HTTPException(status_code=400, detail=f"Google auth error: {error}")
    if not code:
        raise HTTPException(status_code=400, detail="Missing auth code")

    try:
        exchange_code(code)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Token exchange failed: {str(e)}")

    try:
        await asyncio.to_thread(_run_workspace_sync)
    except Exception as e:
        logger.warning(f"Post-connect Google sync warning: {e}")

    frontend_url = _decode_state_frontend(state)
    return RedirectResponse(url=f"{frontend_url}/profile?google=connected")


@router.get("/status")
async def google_auth_status():
    """Return connection status, Drive & Calendar access, and user profile."""
    connected = is_connected()
    profile = get_user_profile() if connected else None
    access = await asyncio.to_thread(check_services_access) if connected else {
        "drive_connected": False,
        "calendar_connected": False,
    }
    return {
        "connected": connected,
        "drive_connected": access["drive_connected"],
        "calendar_connected": access["calendar_connected"],
        "needs_reauth": bool(connected and (not access["drive_connected"] or not access["calendar_connected"])),
        "email": profile.get("email") if profile else None,
        "name": profile.get("name") if profile else None,
        "picture": profile.get("picture") if profile else None,
    }


@router.post("/sync")
async def google_workspace_sync():
    """Sync both Google Calendar appointments and Google Drive workspace folders."""
    if not is_connected():
        raise HTTPException(status_code=400, detail="Google account is not connected.")
    return await asyncio.to_thread(_run_workspace_sync)
