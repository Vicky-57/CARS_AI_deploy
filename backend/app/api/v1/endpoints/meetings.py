"""
app/api/v1/endpoints/meetings.py
────────────────────────────────────────────────────────────────────────
Unified Meeting Scheduling, Free Slots, and Clash Guard Endpoints
Shared between the Web Portal Calendar and WhatsApp Assistant.
────────────────────────────────────────────────────────────────────────
"""
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import meeting_service as ms

router = APIRouter(prefix="/meetings", tags=["Meetings & Calendar Scheduling"])


class CreateMeetingRequest(BaseModel):
    client_name: str
    start_time: str = Field(..., description="UTC ISO datetime string")
    end_time: str = Field(..., description="UTC ISO datetime string")
    client_phone: str = ""
    customer_email: str = ""
    vehicle: str = ""
    deal_type: str = "UNKNOWN"
    lead_id: Optional[str] = None
    project_id: Optional[str] = None
    location_type: str = Field("OFFLINE_ONSITE", description="OFFLINE_ONSITE or ONLINE")
    location_address: str = ""
    title: Optional[str] = None
    notes: str = ""


class RescheduleMeetingRequest(BaseModel):
    start_time: str
    end_time: str


@router.get("/free-slots")
async def get_free_slots(
    day: str = Query(..., description="Date YYYY-MM-DD in Europe/Berlin"),
    duration: int = Query(60, ge=15, le=240),
    is_offline: bool = Query(True),
):
    try:
        parsed_day = date.fromisoformat(day)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format; expected YYYY-MM-DD")

    slots = ms.get_free_slots(parsed_day, duration_minutes=duration, is_offline=is_offline)
    return {
        "date": day,
        "timezone": "Europe/Berlin",
        "duration_minutes": duration,
        "is_offline": is_offline,
        "slots": slots,
    }


@router.get("")
async def list_meetings(limit: int = Query(20, ge=1, le=100), days_ahead: int = Query(14, ge=1, le=90)):
    return {"meetings": ms.list_upcoming_meetings(limit=limit, days_ahead=days_ahead)}


@router.post("")
async def create_meeting(req: CreateMeetingRequest):
    dt_s = ms._parse_iso_utc(req.start_time)
    dt_e = ms._parse_iso_utc(req.end_time)
    if not dt_s or not dt_e or dt_e <= dt_s:
        raise HTTPException(status_code=400, detail="Invalid start_time / end_time")

    res = ms.create_meeting(
        client_name=req.client_name,
        start_utc=dt_s,
        end_utc=dt_e,
        client_phone=req.client_phone,
        customer_email=req.customer_email,
        vehicle=req.vehicle,
        deal_type=req.deal_type,
        lead_id=req.lead_id,
        project_id=req.project_id,
        location_type=req.location_type,
        location_address=req.location_address,
        title=req.title,
        notes=req.notes,
    )
    if res.get("conflict"):
        raise HTTPException(status_code=409, detail={"message": "Time slot conflicts with an existing appointment.", "blocking": res["blocking_events"]})
    return res


@router.patch("/{meeting_id}/reschedule")
async def reschedule_meeting(meeting_id: str, req: RescheduleMeetingRequest):
    dt_s = ms._parse_iso_utc(req.start_time)
    dt_e = ms._parse_iso_utc(req.end_time)
    if not dt_s or not dt_e or dt_e <= dt_s:
        raise HTTPException(status_code=400, detail="Invalid start_time / end_time")
    res = ms.reschedule_meeting(meeting_id, dt_s, dt_e)
    if res.get("not_found"):
        raise HTTPException(status_code=404, detail="Meeting not found")
    if res.get("conflict"):
        raise HTTPException(status_code=409, detail={"message": "Time slot conflicts with an existing appointment.", "blocking": res["blocking_events"]})
    return res


@router.delete("/{meeting_id}")
async def cancel_meeting(meeting_id: str):
    res = ms.cancel_meeting(meeting_id)
    if not res:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return {"cancelled": True, "meeting": res}


class FreeBusyRequest(BaseModel):
    start_time: str
    end_time: str


@router.get("/google-events")
async def get_google_calendar_events(time_min: Optional[str] = None, time_max: Optional[str] = None):
    """Fetch external Google Calendar events for the portal Calendar view."""
    from app.services.google_service import is_connected, check_services_access
    from app.services.google_calendar_service import list_busy_events

    if not is_connected():
        return {"connected": False, "events": []}

    now = datetime.now(timezone.utc)
    dt_min = ms._parse_iso_utc(time_min) if time_min else (now - timedelta(days=14))
    dt_max = ms._parse_iso_utc(time_max) if time_max else (now + timedelta(days=45))
    if not dt_min or not dt_max:
        dt_min = now - timedelta(days=14)
        dt_max = now + timedelta(days=45)

    access = check_services_access()
    if not access.get("calendar_connected"):
        return {"connected": False, "events": []}

    events = list_busy_events(dt_min, dt_max)
    return {"connected": True, "events": events}


@router.post("/google-freebusy")
async def check_google_free_busy(req: FreeBusyRequest):
    """Check Google Calendar busy intervals for a proposed meeting slot."""
    from app.services.google_calendar_service import check_free_busy

    dt_s = ms._parse_iso_utc(req.start_time)
    dt_e = ms._parse_iso_utc(req.end_time)
    if not dt_s or not dt_e:
        return {"connected": False, "busy": []}
    return check_free_busy(dt_s, dt_e)


@router.post("/{meeting_id}/sync-google")
async def sync_single_meeting_to_google(meeting_id: str):
    """Create or update a Supabase meeting in Google Calendar."""
    from database import get_supabase
    from app.services.google_service import is_connected
    from app.services.google_calendar_service import sync_meeting_row

    if not is_connected():
        return {"synced": False, "reason": "Google not connected"}

    rows = get_supabase().table("meetings").select("*").eq("id", meeting_id).limit(1).execute().data or []
    if not rows:
        raise HTTPException(status_code=404, detail="Meeting not found")
    event_id = sync_meeting_row(rows[0])
    return {"synced": bool(event_id), "gcal_event_id": event_id}


@router.delete("/{meeting_id}/sync-google")
async def unsync_single_meeting_from_google(meeting_id: str):
    """Delete a meeting's corresponding Google Calendar event."""
    from database import get_supabase
    from app.services.google_service import is_connected
    from app.services.google_calendar_service import delete_event, _find_event_by_app_id

    if not is_connected():
        return {"deleted": False}

    gcal_id = None
    try:
        rows = get_supabase().table("meetings").select("*").eq("id", meeting_id).limit(1).execute().data or []
        if rows:
            gcal_id = rows[0].get("gcal_event_id")
    except Exception:
        pass
    gcal_id = gcal_id or _find_event_by_app_id(meeting_id)
    if not gcal_id:
        return {"deleted": False}
    ok = delete_event(gcal_id)
    return {"deleted": ok}
