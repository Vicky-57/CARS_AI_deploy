"""
app/api/v1/endpoints/leads.py
────────────────────────────────────────────────────────────────────────
CRM Lead Management Endpoints

  GET    /leads               → List all leads (with optional filters)
  POST   /leads               → Create a new lead manually
  GET    /leads/{lead_id}     → Get single lead with message history
  PATCH  /leads/{lead_id}     → Update lead status / package
  POST   /leads/{lead_id}/convert → Convert lead to project
────────────────────────────────────────────────────────────────────────
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from database import get_supabase
from app.services.supabase_service import get_all_leads
import logging

logger = logging.getLogger("leads")
router = APIRouter(prefix="/leads", tags=["CRM Leads"])

PACKAGE_PRICES = {
    "Essential": 347,
    "Advanced": 1247,
    "Concierge": 2497,
}


class LeadCreateRequest(BaseModel):
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    vehicle_interest: Optional[str] = None
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    intent: Optional[str] = "BUY_INTENT"          # BUY_INTENT or SELL_INTENT
    pipeline_type: Optional[str] = None
    channel: Optional[str] = "MANUAL"
    package: Optional[str] = None
    source: Optional[str] = None
    notes: Optional[str] = None


class LeadUpdateRequest(BaseModel):
    status: Optional[str] = None
    package: Optional[str] = None
    intent: Optional[str] = None
    notes: Optional[str] = None
    is_qualified: Optional[bool] = None
    qualification_stage: Optional[str] = None


@router.get("")
async def list_leads(
    status: Optional[str] = None,
    pipeline_type: Optional[str] = None,
    source: Optional[str] = None,
):
    """List all leads, with optional filters: status, pipeline_type, source."""
    try:
        sb = get_supabase()
        query = sb.table("leads").select("*").order("created_at", desc=True)
        if status:
            query = query.eq("status", status)
        if pipeline_type:
            query = query.eq("pipeline_type", pipeline_type)
        if source:
            query = query.eq("source", source)
        result = query.execute()
        return {
            "total": len(result.data),
            "leads": result.data
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("")
async def create_lead(req: LeadCreateRequest):
    """Create a new lead manually from portal or API."""
    try:
        sb = get_supabase()
        intent_val = req.intent or ("SELL_INTENT" if req.pipeline_type == "SELL" else "BUY_INTENT")
        if intent_val in ("BUY", "SELL"):
            intent_val = f"{intent_val}_INTENT"
        notes_parts = [p for p in [req.notes, f"Vehicle: {req.vehicle_interest}" if req.vehicle_interest else None] if p]
        payload = {
            "name": req.name,
            "phone": req.phone,
            "email": req.email,
            "intent": intent_val,
            "channel": (req.channel or req.source or "MANUAL").upper(),
            "status": "NEW",
            "notes": "\n".join(notes_parts) if notes_parts else None,
        }
        if req.manufacturer:
            payload["manufacturer"] = req.manufacturer
        if req.model or req.vehicle_interest:
            payload["model"] = req.model or req.vehicle_interest
        clean = {k: v for k, v in payload.items() if v is not None}
        result = sb.table("leads").insert(clean).execute()
        return {"success": True, "lead": result.data[0] if result.data else clean}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{lead_id}")
async def get_lead(lead_id: str):
    """Get a single lead by ID, including its communication history timeline."""
    try:
        sb = get_supabase()
        lead_res = sb.table("leads").select("*").eq("id", lead_id).execute()
        if not lead_res.data:
            raise HTTPException(status_code=404, detail="Lead not found")
        lead = lead_res.data[0]

        # Fetch communication messages linked to this lead
        try:
            msgs_res = sb.table("communications").select("*").eq("lead_id", lead_id).order("timestamp").execute()
            lead["message_history"] = msgs_res.data or []
        except Exception:
            lead["message_history"] = []
        return lead
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/{lead_id}")
async def update_lead(lead_id: str, req: LeadUpdateRequest):
    """Update a lead's status, intent, or notes."""
    try:
        sb = get_supabase()
        raw = req.model_dump(exclude_none=True)
        allowed = {"status", "intent", "notes", "is_qualified", "qualification_stage"}
        updates = {k: v for k, v in raw.items() if k in allowed}
        if not updates:
            raise HTTPException(status_code=400, detail="No valid fields to update")
        result = sb.table("leads").update(updates).eq("id", lead_id).execute()
        return {"success": True, "lead": result.data[0] if result.data else {}}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{lead_id}/convert")
async def convert_lead_to_project(lead_id: str):
    """
    Convert a qualified lead into an active project (v3 schema).
    Auto-creates a 3-tier Google Drive folder structure when Google Drive is connected.
    """
    try:
        sb = get_supabase()
        lead_res = sb.table("leads").select("*").eq("id", lead_id).execute()
        if not lead_res.data:
            raise HTTPException(status_code=404, detail="Lead not found")
        lead = lead_res.data[0]

        intent_str = (lead.get("intent") or "BUY_INTENT").upper()
        p_type = "SELL" if "SELL" in intent_str else "BUY"
        veh = " ".join(str(lead.get(k)) for k in ("manufacturer", "model") if lead.get(k)).strip() or lead.get("vehicle_interest") or "Vehicle TBD"

        project_data = {
            "client_name": lead.get("name") or "Client",
            "client_phone": lead.get("phone"),
            "client_email": lead.get("email"),
            "project_type": p_type,
            "target_vehicle": veh,
            "status": "ACTIVE",
            "current_stage": "Intake & Onboarding",
        }
        clean_proj = {k: v for k, v in project_data.items() if v is not None}
        proj_res = sb.table("projects").insert(clean_proj).execute()
        project = proj_res.data[0] if proj_res.data else clean_proj
        project_id = project.get("id", lead_id)

        drive_result = {}
        try:
            from app.services.google_service import is_connected
            if is_connected():
                from app.services.gdrive_service import create_customer_folder_structure
                drive_result = create_customer_folder_structure(
                    customer_name=lead.get("name", "Unknown"),
                    project_id=str(project_id),
                )
        except Exception as drive_err:
            logger.warning(f"Drive folder creation failed: {drive_err}")
            drive_result = {"error": str(drive_err)}

        sb.table("leads").update({"status": "CONVERTED"}).eq("id", lead_id).execute()

        return {
            "success": True,
            "project": project,
            "drive_folders": drive_result,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
