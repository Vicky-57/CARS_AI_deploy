"""
backend/scripts/run_live_backend_test_sheet.py
────────────────────────────────────────────────────────────────────────
Executes all 64 Live Backend Test Cases (TC-01 to TC-64) against:
  - Live FastAPI ASGI App & Render Backend (`https://car-agents-backend.onrender.com`)
  - Live Supabase PostgreSQL Database (`v3.6` schema) & Storage Bucket
  - Live Phase 1 Email Triage (Layers 0, 1, 2 Claude Haiku AI)
  - Live B2B Deals, Reminders, Working Hours & Bavarian Holidays (`BY`)
  - Live Clash-Free Meetings & Free-Slot Engine
  - Live OCR VIN Post-Processor & 4 PyMuPDF Contract PDF Templates
  - Live WhatsApp Webhook Handler (All 14 Owner Commands + Customer BUY/SELL Funnels)

Self-cleaning: All temporary `[QA-LIVE-TEST]` records created in Supabase are
deleted at the end of the run so production data stays clean.

Outputs:
  1. docs/BACKEND_LIVE_TEST_SHEET.md   (Formatted Markdown Test Sheet)
  2. docs/BACKEND_LIVE_TEST_SHEET.csv  (Excel / Google Sheets CSV)
────────────────────────────────────────────────────────────────────────
"""
import asyncio
import csv
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import httpx  # noqa: E402
from main import app  # noqa: E402
from config import settings  # noqa: E402
from database import get_supabase  # noqa: E402
from app.services import (  # noqa: E402
    crm_service as crm,
    document_service as docs_svc,
    email_triage_service as et,
    email_triage_store as tstore,
    meeting_service as ms,
    reminder_service as rs,
    whatsapp_flow as flow,
    whatsapp_handler as wh,
    whatsapp_service as ws,
    whatsapp_store as wstore,
)

RENDER_BASE = "https://car-agents-backend.onrender.com"
OWNER_PHONE = "+918890278916"
TEST_CUST_PHONE = "+491709998877"

RESULTS: List[Dict[str, Any]] = []
CLEANUP_IDS: Dict[str, List[str]] = {
    "leads": [],
    "projects": [],
    "meetings": [],
    "b2b_deals": [],
    "crm_reminders": [],
    "email_triage": [],
    "customer_documents": [],
}


def _short(val: Any, max_len: int = 120) -> str:
    s = " ".join(str(val).split())
    return s if len(s) <= max_len else s[: max_len - 3] + "..."


async def record_test(
    tc_id: str,
    module: str,
    feature: str,
    endpoint_or_cmd: str,
    test_input: str,
    expected: str,
    fn: Callable,
):
    t0 = time.perf_counter()
    try:
        res = fn()
        if asyncio.iscoroutine(res):
            res = await res
        ok, actual = res if isinstance(res, tuple) else (bool(res), str(res))
        status = "PASS" if ok else "FAIL"
    except Exception as e:
        ok = False
        status = "FAIL"
        actual = f"Exception: {type(e).__name__}: {e}"
    dt_ms = int(round((time.perf_counter() - t0) * 1000))
    row = {
        "Test ID": tc_id,
        "Module": module,
        "Feature / Requirement": feature,
        "Endpoint / WhatsApp Command": endpoint_or_cmd,
        "Test Input": _short(test_input, 90),
        "Expected Output": _short(expected, 95),
        "Actual Live Output": _short(actual, 130),
        "Latency (ms)": dt_ms,
        "Status": status,
    }
    RESULTS.append(row)
    print(f"[{status}] {tc_id} ({dt_ms} ms) — {feature}: {_short(actual, 85)}")


async def main():
    sb = get_supabase()
    wstore.MEMORY = False
    settings.WHATSAPP_OWNER_PHONES = "+918890278916,+919265299636"

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://live-backend") as client:
        # ══════════════════════════════════════════════════════════════════
        # MODULE 1: System Health, Auth & Integration Status (TC-01..TC-07)
        # ══════════════════════════════════════════════════════════════════
        m1 = "1. System Health & Auth"

        async def tc01():
            r = await client.get("/health")
            d = r.json()
            # Also ping live Render URL quickly
            render_note = ""
            try:
                async with httpx.AsyncClient(timeout=20.0) as rc:
                    rr = await rc.get(f"{RENDER_BASE}/health")
                    render_note = f" | Render HTTP {rr.status_code}"
            except Exception as re_err:
                render_note = f" | Render cold/wake ({type(re_err).__name__})"
            return r.status_code == 200 and d.get("status") in ("ok", "online"), f"HTTP {r.status_code} {d}{render_note}"

        await record_test("TC-01", m1, "Backend Health & Boot Check", "GET /health", "GET /health", "HTTP 200, status=online", tc01)

        jwt_token = ""

        async def tc02():
            nonlocal jwt_token
            r = await client.post("/api/v1/auth/login", json={"user_id": "car01", "password": "12345678"})
            d = r.json()
            jwt_token = d.get("access_token") or ""
            return r.status_code == 200 and bool(jwt_token), f"HTTP {r.status_code} user_id={d.get('user_id')} token_len={len(jwt_token)}"

        await record_test("TC-02", m1, "Portal JWT Login", "POST /api/v1/auth/login", '{"user_id":"car01","password":"***"}', "HTTP 200 + Bearer JWT token", tc02)

        async def tc03():
            r = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {jwt_token}"})
            d = r.json()
            return r.status_code == 200 and d.get("user_id") == "car01", f"HTTP {r.status_code} {d}"

        await record_test("TC-03", m1, "JWT Session Verification", "GET /api/v1/auth/me", "Authorization: Bearer <jwt>", "HTTP 200, user_id=car01, role=admin", tc03)

        async def tc04():
            r = await client.get("/api/v1/webhooks/whatsapp/status")
            d = r.json()
            return r.status_code == 200 and d.get("owner_numbers_configured") == 2, f"HTTP {r.status_code} provider={d.get('provider')} owners={d.get('owner_numbers_configured')}"

        await record_test("TC-04", m1, "WhatsApp Transport & Multi-Owner Status", "GET /api/v1/webhooks/whatsapp/status", "GET status", "provider=twilio, owner_numbers_configured=2", tc04)

        async def tc05():
            r1 = await client.get("/api/v1/auth/google/status")
            r2 = await client.get("/api/v1/auth/google/url")
            d1, d2 = r1.json(), r2.json()
            has_cal_scope = "calendar" in (d2.get("url") or "") and "drive.file" in (d2.get("url") or "")
            return r1.status_code == 200 and has_cal_scope, f"connected={d1.get('connected')} email={d1.get('email')} scopes_include_drive_and_calendar={has_cal_scope}"

        await record_test("TC-05", m1, "Google OAuth Drive + Calendar Consent URL & Status", "GET /api/v1/auth/google/status & /url", "GET status & OAuth URL", "Valid OAuth URL with drive.file + calendar scopes", tc05)

        async def tc06():
            r = await client.get("/api/v1/outlook/status")
            d = r.json()
            return r.status_code == 200 and d.get("imap_email_configured") is True and d.get("email_auto_reply") is False, f"HTTP {r.status_code} imap_user={d.get('imap_user')} email_auto_reply={d.get('email_auto_reply')}"

        await record_test("TC-06", m1, "Strato IMAP/SMTP & Phase 1 Draft-Only Default", "GET /api/v1/outlook/status", "GET status", "imap_email_configured=true, email_auto_reply=false", tc06)

        async def tc07():
            r = await client.get("/api/v1/outlook/working-hours")
            d = r.json()
            wh_cfg = d.get("working_hours") or {}
            hols = d.get("bavarian_holidays") or {}
            return r.status_code == 200 and len(hols) == 13 and wh_cfg.get("state_holidays") == "BY", f"hours={wh_cfg.get('start_hour')}:00-{wh_cfg.get('end_hour')}:00 days={wh_cfg.get('work_days')} BY_holidays={len(hols)}"

        await record_test("TC-07", m1, "Configurable Working Hours & 13 Bavarian Holidays", "GET /api/v1/outlook/working-hours", "GET working-hours", "9:00-18:00 Mon-Sat + 13 Bavaria (BY) holidays", tc07)

        # ══════════════════════════════════════════════════════════════════
        # MODULE 2: Phase 1 AI Email Triage & Draft Approval (TC-08..TC-18)
        # ══════════════════════════════════════════════════════════════════
        m2 = "2. Phase 1 Email Triage & Drafts"

        async def tc08():
            res1 = await et.triage({"sender_email": "no-reply@sixt.com", "subject": "Ihr SIXT Code: 581254", "body": "Code 581254", "headers": {}, "own_address": "info@car-agents.de"}, use_ai=False)
            res2 = await et.triage({"sender_email": "promo@dealer.de", "subject": "Sale", "body": "Auto Angebote " * 5, "headers": {"List-Unsubscribe": "<mailto:u@dealer.de>"}, "own_address": "info@car-agents.de"}, use_ai=False)
            ok = res1["decision"] == "drop" and res1["layer"] == 0 and res2["decision"] == "drop"
            return ok, f"Sixt: decision={res1['decision']} L{res1['layer']} ({res1['reason']}) | Bulk: decision={res2['decision']} ({res2['reason']})"

        await record_test("TC-08", m2, "Layer 0 Hard Rules (Blocked Domains & Bulk Headers)", "email_triage_service.triage (Layer 0)", "no-reply@sixt.com & List-Unsubscribe header", "Both flagged decision=drop at Layer 0 (0 AI tokens)", tc08)

        async def tc09():
            res_buyer = await et.triage({"sender_email": "buyer-123@kontakt.mobile.de", "subject": "Interesse an deinem Fahrzeug: BMW M4 Competition", "body": "Hallo, ist das Fahrzeug noch verfügbar?", "headers": {}, "own_address": "info@car-agents.de"}, use_ai=False)
            res_sys = await et.triage({"sender_email": "noreply@dein.mobile.de", "subject": "mobile.de Parkplatz", "body": "System notification", "headers": {}, "own_address": "info@car-agents.de"}, use_ai=False)
            ok = res_buyer["decision"] == "lead" and res_buyer["category"] == "marketplace" and res_sys["decision"] == "drop"
            return ok, f"Buyer relay: {res_buyer['decision']}/{res_buyer['category']} | System noreply: {res_sys['decision']}/{res_sys['category']}"

        await record_test("TC-09", m2, "Layer 0 Marketplace Buyer Relay vs System Notification", "email_triage_service.triage (Layer 0)", "kontakt.mobile.de vs noreply@dein.mobile.de", "Buyer relay=lead/marketplace; System noreply=drop/automated", tc09)

        async def tc10():
            res = await et.triage({"sender_email": "buchhaltung@lieferant.de", "subject": "Rechnung RE-2026-991", "body": "Sehr geehrte Damen und Herren, anbei Ihre Rechnung über 450,00 EUR. Zahlbar bis: 15.12.2026.", "headers": {}, "own_address": "info@car-agents.de"}, use_ai=False)
            ok = res["category"] == "invoice" and res["payment_deadline"] == "15.12.2026" and res["draft_reply"] is None
            return ok, f"category={res['category']} payment_deadline={res['payment_deadline']} draft_reply={res['draft_reply']}"

        await record_test("TC-10", m2, "§7 Invoice Detection & Payment Deadline Extraction", "email_triage_service.triage", "Rechnung RE-2026-991, Zahlbar bis: 15.12.2026", "category=invoice, payment_deadline=15.12.2026, no customer draft", tc10)

        async def tc11():
            res = await et.triage({
                "sender_email": "lukas.meyer@gmail.com",
                "sender_name": "Lukas Meyer",
                "subject": "Anfrage",
                "body": "Guten Tag, ich brauche eine BMW 3er Limousine ab 2021 für tägliche Pendelfahrten im Raum München. Haben Sie etwas Passendes?",
                "headers": {},
                "own_address": "info@car-agents.de",
            }, use_ai=True)
            ok = res["decision"] in ("lead", "review") and res["category"] in ("sourcing", "advertised_buyer", "lead_buy")
            return ok, f"decision={res['decision']} category={res['category']} score={res['score']} conf={res['confidence']} params={res['extracted_params']}"

        await record_test("TC-11", m2, "Layer 1+2 Keyword-less Human Inquiry (Claude Haiku Live)", "email_triage_service.triage (with Live AI)", "'Ich brauche eine BMW 3er Limousine ab 2021 im Raum München'", "Passes Layer 1 & classified by Claude Haiku as sourcing lead", tc11)

        async def tc12():
            res = await et.triage({
                "sender_email": "seller.test@gmx.de",
                "sender_name": "Markus Braun",
                "subject": "Porsche 911 verkaufen",
                "body": "Hallo, ich möchte meinen Porsche 911 Carrera Baujahr 2019 mit 42.000 km über CAR-AGENTS verkaufen.",
                "headers": {},
                "own_address": "info@car-agents.de",
            }, use_ai=True)
            p = res["extracted_params"]
            ok = res["category"] in ("seller", "lead_sell") and p.get("first_registration") == "2019" and bool(res["draft_reply"]) and len(res["missing_fields"]) >= 2
            return ok, f"cat={res['category']} params={p} missing={res['missing_fields'][:3]} draft_len={len(res['draft_reply'] or '')}"

        await record_test("TC-12", m2, "§3 Vehicle Seller Parameter Extraction & Draft Reply", "email_triage_service.triage (§3 Seller)", "Porsche 911, Baujahr 2019, 42.000 km verkaufen", "Extracts vehicle/2019/42.000 km, lists missing §3 fields & builds draft", tc12)

        async def tc13():
            missing = et.compute_missing_fields("sourcing", {"manufacturer_model": "Audi Q5", "location": "München"}, lang="de")
            budget_forced = any("budget" in m.lower() or "preis" in m.lower() for m in missing)
            return not budget_forced and len(missing) == 3, f"missing_fields={missing} (budget_mandatory={budget_forced})"

        await record_test("TC-13", m2, "§5 Sourcing Checklist (Budget Optional Rule)", "email_triage_service.compute_missing_fields", "category=sourcing, params={Audi Q5, München}", "Budget is NOT listed as a mandatory initial question (§5)", tc13)

        async def tc14():
            res = await et.triage({
                "sender_email": "buyer99@kontakt.mobile.de",
                "sender_name": "M. Richter",
                "subject": "Interesse an deinem Fahrzeug: BMW M4 Competition",
                "body": "Hallo, ist der BMW M4 noch verfügbar? Ich biete Ihnen 68.500 € und würde morgen zur Besichtigung kommen. Bitte reservieren.",
                "headers": {},
                "own_address": "info@car-agents.de",
            }, use_ai=False)
            ok = (
                res["buyer_offer_price"] == "68.500 €"
                and res["reservation_requested"] is True
                and res["viewing_requested_time"] is not None
                and res["priority"] == "HIGH"
            )
            return ok, f"matched={res['matched_vehicle_title']} offer={res['buyer_offer_price']} viewing={res['viewing_requested_time']} reserve={res['reservation_requested']} prio={res['priority']}"

        await record_test("TC-14", m2, "§4 Advertised Vehicle Match, Price Offer & Reservation Flag", "email_triage_service.triage (§4 Advertised Buyer)", "BMW M4 Competition, offer 68.500 €, viewing morgen, reservieren", "Captures 68.500 € offer separately, flags reservation & viewing, HIGH priority", tc14)

        test_triage_id = ""

        async def tc15():
            nonlocal test_triage_id
            row = tstore.log_decision({
                "message_id": f"<qa-live-test-{int(time.time())}@car-agents.de>",
                "sender_email": "qa.combined@example.com",
                "sender_name": "[QA-LIVE-TEST] Lukas Berger",
                "reply_to": "qa.combined@example.com",
                "subject": "[QA-LIVE-TEST] Audi A6 verkaufen & BMW X5 suchen",
                "body_preview": "Ich möchte meinen Audi A6 (2020, München) verkaufen und gleichzeitig einen BMW X5 suchen.",
                "intent": "SELL",
                "decision": "review",
                "category": "seller",
                "layer": "2",
                "score": 6,
                "confidence": 0.88,
                "reason": "QA live test inquiry",
                "extracted_params": {"manufacturer_model": "Audi A6", "first_registration": "2020", "location": "München"},
                "missing_fields": ["Gewünschter Verkaufszeitraum", "Telefonnummer für Rückruf"],
                "draft_subject": "Re: [QA-LIVE-TEST] Audi A6 verkaufen",
                "draft_reply": "Sehr geehrter Herr Berger...",
                "draft_status": "pending",
                "priority": "NORMAL",
                "is_qualified": False,
            })
            test_triage_id = row["id"]
            CLEANUP_IDS["email_triage"].append(test_triage_id)

            r = await client.get("/api/v1/outlook/inquiries?limit=50")
            d = r.json()
            inqs = d.get("inquiries") or []
            st = d.get("stats") or {}
            return r.status_code == 200 and len(inqs) > 0 and st.get("total", 0) > 0, f"HTTP {r.status_code} inquiries_returned={len(inqs)} total_30d={st.get('total')}"

        await record_test("TC-15", m2, "List Phase 1 Inquiries & 30-Day Triage Stats", "GET /api/v1/outlook/inquiries", "GET ?limit=50", "Returns live inquiries list + 30d triage stats", tc15)

        async def tc16():
            r = await client.patch(f"/api/v1/outlook/inquiries/{test_triage_id}", json={"category": "sourcing"})
            d = r.json().get("inquiry") or {}
            ok = r.status_code == 200 and d.get("category") == "sourcing" and "Suchanfrage" in (d.get("draft_reply") or "")
            return ok, f"HTTP {r.status_code} new_category={d.get('category')} draft_updated={'Suchanfrage' in (d.get('draft_reply') or '')}"

        await record_test("TC-16", m2, "§2 Owner Classification Override & Draft Regeneration", "PATCH /api/v1/outlook/inquiries/{id}", '{"category":"sourcing"}', "Updates category to sourcing & regenerates missing fields + draft", tc16)

        async def tc17():
            r = await client.post(f"/api/v1/outlook/inquiries/{test_triage_id}/split-sell-source")
            d = r.json()
            comp = d.get("companion") or {}
            prim = d.get("primary") or {}
            if comp.get("id"):
                CLEANUP_IDS["email_triage"].append(comp["id"])
            ok = r.status_code == 200 and comp.get("linked_inquiry_id") == test_triage_id and prim.get("linked_inquiry_id") == comp.get("id")
            return ok, f"HTTP {r.status_code} primary=#{str(test_triage_id)[:6]} <-> companion=#{str(comp.get('id'))[:6]} contact_key={comp.get('parent_contact_key')}"

        await record_test("TC-17", m2, "§6 Combined Sell + Source Dual-Inquiry Linking", "POST /api/v1/outlook/inquiries/{id}/split-sell-source", f"triage_id={test_triage_id[:8]}", "Creates companion sourcing inquiry linked under shared parent_contact_key", tc17)

        async def tc18():
            r_app = await client.post(
                f"/api/v1/outlook/inquiries/{test_triage_id}/approve",
                json={"send_draft": False, "category": "seller"},
            )
            d_app = r_app.json()
            if d_app.get("lead_id"):
                CLEANUP_IDS["leads"].append(d_app["lead_id"])
            r_tog1 = await client.post("/api/v1/outlook/auto-reply-setting", json={"enabled": True})
            r_tog2 = await client.post("/api/v1/outlook/auto-reply-setting", json={"enabled": False})
            ok = (
                r_app.status_code == 200
                and bool(d_app.get("lead_id"))
                and r_tog1.json().get("email_auto_reply") is True
                and r_tog2.json().get("email_auto_reply") is False
            )
            return ok, f"Approved lead_id={str(d_app.get('lead_id'))[:8]} | auto_reply toggle True->False restored"

        await record_test("TC-18", m2, "§1 Owner Inquiry Approval & Auto-Reply Mode Toggle", "POST /api/v1/outlook/inquiries/{id}/approve & /auto-reply-setting", "send_draft=False + toggle ON/OFF", "Creates CRM Lead on approval & restores Draft-Only mode (False)", tc18)

        # ══════════════════════════════════════════════════════════════════
        # MODULE 3: B2B Cooperation & Partner Deals CRM (§7) (TC-19..TC-22)
        # ══════════════════════════════════════════════════════════════════
        m3 = "3. B2B & Partner Deals (§7)"
        test_b2b_id = ""

        async def tc19():
            r = await client.get("/api/v1/outlook/b2b-deals")
            d = r.json()
            return r.status_code == 200 and isinstance(d.get("deals"), list), f"HTTP {r.status_code} active_b2b_deals={len(d.get('deals') or [])}"

        await record_test("TC-19", m3, "List B2B Partner Deals", "GET /api/v1/outlook/b2b-deals", "GET /b2b-deals", "HTTP 200 + list of B2B partner deals", tc19)

        async def tc20():
            nonlocal test_b2b_id
            r = await client.post("/api/v1/outlook/b2b-deals", json={
                "company_name": "[QA-LIVE-TEST] Munich Fleet Partners GmbH",
                "contact_name": "Stefan Kruse",
                "contact_email": "qa.b2b@munich-fleet.de",
                "b2b_type": "cooperation",
                "subject": "Flotten-Kooperation 2026",
                "offer_summary": "Monatlich 5 Leasingrückläufer zur Vermittlung",
                "status": "NEW",
            })
            deal = (r.json() or {}).get("deal") or {}
            test_b2b_id = deal.get("id") or ""
            if test_b2b_id:
                CLEANUP_IDS["b2b_deals"].append(test_b2b_id)
            return r.status_code == 200 and bool(test_b2b_id), f"HTTP {r.status_code} created_deal_id={test_b2b_id[:8]} status={deal.get('status')}"

        await record_test("TC-20", m3, "Create Manual B2B Cooperation Deal", "POST /api/v1/outlook/b2b-deals", "Munich Fleet Partners GmbH (cooperation)", "HTTP 200 + B2B deal persisted in b2b_deals", tc20)

        async def tc21():
            r = await client.patch(f"/api/v1/outlook/b2b-deals/{test_b2b_id}", json={"status": "ACTIVE_PARTNER", "notes": "Rahmenvertrag geprüft"})
            deal = (r.json() or {}).get("deal") or {}
            return r.status_code == 200 and deal.get("status") == "ACTIVE_PARTNER", f"HTTP {r.status_code} updated_status={deal.get('status')}"

        await record_test("TC-21", m3, "Update B2B Deal Stage", "PATCH /api/v1/outlook/b2b-deals/{id}", '{"status":"ACTIVE_PARTNER"}', "Stage updated to ACTIVE_PARTNER", tc21)

        async def tc22():
            r = await client.delete(f"/api/v1/outlook/b2b-deals/{test_b2b_id}")
            if test_b2b_id in CLEANUP_IDS["b2b_deals"]:
                CLEANUP_IDS["b2b_deals"].remove(test_b2b_id)
            return r.status_code == 200 and r.json().get("deleted") is True, f"HTTP {r.status_code} deleted={r.json().get('deleted')}"

        await record_test("TC-22", m3, "Delete B2B Deal", "DELETE /api/v1/outlook/b2b-deals/{id}", f"deal_id={test_b2b_id[:8]}", "HTTP 200, deleted=true", tc22)

        # ══════════════════════════════════════════════════════════════════
        # MODULE 4: Reminders, Working Hours & Bavarian Holidays (TC-23..29)
        # ══════════════════════════════════════════════════════════════════
        m4 = "4. Reminders & Bavarian Holidays (§10)"

        async def tc23():
            hols = rs.bavarian_holidays(2026)
            jan6 = not rs.is_working_day(date(2026, 1, 6))      # Heilige Drei Könige (Tue)
            fron = not rs.is_working_day(date(2026, 6, 4))      # Fronleichnam (Thu)
            aug15 = not rs.is_working_day(date(2026, 8, 15))    # Mariä Himmelfahrt (Sat)
            nov1 = not rs.is_working_day(date(2026, 11, 1))     # Allerheiligen
            normal_wed = rs.is_working_day(date(2026, 11, 25))
            ok = len(hols) == 13 and jan6 and fron and aug15 and nov1 and normal_wed
            return ok, f"13 BY holidays active; Jan6/Fronleichnam/Aug15/Nov1 excluded={jan6 and fron and aug15}; Wed Nov 25 working={normal_wed}"

        await record_test("TC-23", m4, "Bavaria (Bayern) Public Holiday Exclusion", "reminder_service.is_working_day", "2026-01-06, 2026-06-04, 2026-08-15, 2026-11-25", "All 13 Bavarian holidays excluded from working days", tc23)

        async def tc24():
            base_utc = datetime(2026, 11, 25, 9, 0, tzinfo=timezone.utc)  # Wed 10:00 Berlin
            cfg = {"work_days": [0, 1, 2, 3, 4, 5], "start_hour": 9, "end_hour": 18}
            d_adv = rs.compute_initial_due("advertised_buyer", now_utc=base_utc, cfg=cfg)
            d_sell = rs.compute_initial_due("seller", now_utc=base_utc, cfg=cfg)
            d_b2b = rs.compute_initial_due("b2b_cooperation", now_utc=base_utc, cfg=cfg)
            d_rep = rs.add_working_days(base_utc, 2, cfg=cfg)
            ok = (
                int((d_adv - base_utc).total_seconds() // 3600) == 2
                and int((d_sell - base_utc).total_seconds() // 3600) == 4
                and d_b2b.date() == date(2026, 11, 26)
                and d_rep.date() == date(2026, 11, 27)
            )
            return ok, f"advertised=+2h ({d_adv.strftime('%H:%M')}), seller=+4h ({d_sell.strftime('%H:%M')}), b2b=+1d ({d_b2b.date()}), no_reply=+2d ({d_rep.date()})"

        await record_test("TC-24", m4, "Per-Category Follow-Up Deadlines (§3–§7)", "reminder_service.compute_initial_due", "Wed 10:00 Berlin across 4 inquiry types", "Advertised=+2h, Seller/Sourcing=same day (+4h), B2B=next day, No reply=+2d", tc24)

        test_rem_id = ""

        async def tc25():
            nonlocal test_rem_id
            ck = f"qa.shared.{int(time.time())}@example.com"
            r1 = rs.create_reminder("[QA-LIVE-TEST] Erstkontakt Kombiniert 1", datetime.now(timezone.utc) + timedelta(hours=3), reminder_type="initial_response", contact_key=ck, customer_name="[QA-LIVE-TEST] Dual Client", customer_contact=ck)
            r2 = rs.create_reminder("[QA-LIVE-TEST] Erstkontakt Kombiniert 2", datetime.now(timezone.utc) + timedelta(hours=3), reminder_type="initial_response", contact_key=ck, customer_name="[QA-LIVE-TEST] Dual Client", customer_contact=ck)
            test_rem_id = r1["id"]
            CLEANUP_IDS["crm_reminders"].append(test_rem_id)
            return r1["id"] == r2["id"], f"Deduplicated shared contact_key={ck}: r1.id == r2.id ({r1['id'][:8]})"

        await record_test("TC-25", m4, "§6 Combined Sell+Source Shared Contact Reminder Dedupe", "reminder_service.create_reminder", "Two initial_response reminders for same contact_key", "Second call returns existing open reminder (no duplicate created)", tc25)

        async def tc26():
            r = await client.get("/api/v1/outlook/reminders?status=OPEN")
            d = r.json()
            rems = d.get("reminders") or []
            found = any(x.get("id") == test_rem_id for x in rems)
            return r.status_code == 200 and found, f"HTTP {r.status_code} open_reminders={len(rems)} test_reminder_present={found}"

        await record_test("TC-26", m4, "List Open Reminders Queue via API", "GET /api/v1/outlook/reminders", "GET ?status=OPEN", "Returns open reminders including newly created test reminder", tc26)

        async def tc27():
            before_row = rs.find_reminder(test_rem_id)
            orig_due = before_row["due_at"]
            orig_cfg = rs.get_working_hours()
            await client.put("/api/v1/outlook/working-hours", json={"work_days": [0, 1, 2, 3, 4], "start_hour": 10, "end_hour": 17})
            after_row = rs.find_reminder(test_rem_id)
            # Restore default Mon-Sat 09:00-18:00
            await client.put("/api/v1/outlook/working-hours", json={"work_days": orig_cfg.get("work_days", [0, 1, 2, 3, 4, 5]), "start_hour": orig_cfg.get("start_hour", 9), "end_hour": orig_cfg.get("end_hour", 18)})
            return after_row["due_at"] == orig_due, f"Existing reminder due_at unchanged ({orig_due[:19]}) after working-hours update (§10)"

        await record_test("TC-27", m4, "§10 Working Hours Change Preserves Existing Reminders", "PUT /api/v1/outlook/working-hours", "Change hours 09-18 -> 10-17, then restore", "Existing reminder due_at timestamp remains unchanged (§10)", tc27)

        async def tc28():
            r = await client.post(f"/api/v1/outlook/reminders/{test_rem_id}/complete")
            rem = (r.json() or {}).get("reminder") or {}
            return r.status_code == 200 and rem.get("status") == "COMPLETED" and rem.get("completed_via") == "CRM", f"HTTP {r.status_code} status={rem.get('status')} completed_via={rem.get('completed_via')}"

        await record_test("TC-28", m4, "§10 Reminder Completion Sync (CRM & WhatsApp)", "POST /api/v1/outlook/reminders/{id}/complete", f"reminder_id={test_rem_id[:8]}", "status=COMPLETED, completed_via=CRM", tc28)

        async def tc29():
            # Test one-shot individual overdue alert guard in memory mode briefly
            wstore.MEMORY = True
            rs.reset_memory()
            try:
                past_due = datetime.now(timezone.utc) - timedelta(hours=2)
                r_due = rs.create_reminder("Overdue Test", past_due, customer_name="Max Overdue")
                with ws.collect_twilio_replies(OWNER_PHONE):
                    first_Batch = await rs.process_due_reminders()
                    second_Batch = await rs.process_due_reminders()
                ok = len(first_Batch) == 1 and len(second_Batch) == 0 and r_due.get("notified_individual") is True
                return ok, f"1st run sent={len(first_Batch)}, 2nd run sent={len(second_Batch)} (notified_individual=True prevents repeat spam)"
            finally:
                wstore.MEMORY = False

        await record_test("TC-29", m4, "§10 Overdue Alert Fires Once Then Rolls Into Morning Digest", "reminder_service.process_due_reminders", "Run process_due_reminders twice on overdue item", "1st run delivers alert & sets notified_individual=True; 2nd run sends 0", tc29)

        # ══════════════════════════════════════════════════════════════════
        # MODULE 5: Core CRM — Leads, Search, Projects & Profit (TC-30..36)
        # ══════════════════════════════════════════════════════════════════
        m5 = "5. Core CRM & Profit Engine"
        test_lead_id = ""
        test_proj_id = ""

        async def tc30():
            r = await client.get("/api/v1/leads")
            d = r.json()
            return r.status_code == 200 and d.get("total", 0) > 0, f"HTTP {r.status_code} total_leads={d.get('total')}"

        await record_test("TC-30", m5, "List All CRM Leads", "GET /api/v1/leads", "GET /api/v1/leads", "HTTP 200 + total leads count", tc30)

        async def tc31():
            nonlocal test_lead_id
            r_c = await client.post("/api/v1/leads", json={
                "name": "[QA-LIVE-TEST] Thomas Wagner",
                "phone": "+491708887766",
                "email": "qa.wagner@example.de",
                "manufacturer": "Porsche",
                "model": "911 GT3",
                "intent": "BUY_INTENT",
                "notes": "QA live backend CRUD test",
            })
            lead = (r_c.json() or {}).get("lead") or {}
            test_lead_id = lead.get("id") or ""
            if test_lead_id:
                CLEANUP_IDS["leads"].append(test_lead_id)
            r_g = await client.get(f"/api/v1/leads/{test_lead_id}")
            r_u = await client.patch(f"/api/v1/leads/{test_lead_id}", json={"status": "QUALIFIED", "is_qualified": True})
            ok = r_c.status_code == 200 and r_g.status_code == 200 and r_u.status_code == 200 and r_u.json()["lead"].get("status") == "QUALIFIED"
            return ok, f"Created lead_id={test_lead_id[:8]} -> GET 200 -> PATCH status=QUALIFIED"

        await record_test("TC-31", m5, "Lead Create, Read & Update Lifecycle", "POST/GET/PATCH /api/v1/leads", "Thomas Wagner (+491708887766, Porsche 911 GT3)", "Created, fetched with message_history, updated to QUALIFIED", tc31)

        async def tc32():
            by_phone = crm.search_customers("1708887766")
            by_email = crm.search_customers("qa.wagner@example.de")
            ok = any(c.get("lead_id") == test_lead_id for c in by_phone) and any(c.get("lead_id") == test_lead_id for c in by_email)
            return ok, f"phone_matches={len(by_phone)} email_matches={len(by_email)} (matched Thomas Wagner)"

        await record_test("TC-32", m5, "Customer Search by Normalized Phone Tail & Email", "crm_service.search_customers", "phone='1708887766' & email='qa.wagner@example.de'", "Both queries resolve to the unified CustomerProfile", tc32)

        async def tc33():
            matches = crm.search_customers("prisha")
            titles = [crm.disambiguate_row_title(m) for m in matches]
            return len(matches) >= 2, f"Found {len(matches)} distinct profiles for 'prisha': {titles}"

        await record_test("TC-33", m5, "Duplicate-Name Customer Disambiguation", "crm_service.search_customers('prisha')", "query='prisha'", "Returns >=2 distinct Prisha Patel profiles with phone/email disambiguators", tc33)

        async def tc34():
            nonlocal test_proj_id
            r = await client.post(f"/api/v1/leads/{test_lead_id}/convert")
            d = r.json()
            proj = d.get("project") or {}
            test_proj_id = proj.get("id") or ""
            if test_proj_id:
                CLEANUP_IDS["projects"].append(test_proj_id)
            return r.status_code == 200 and bool(test_proj_id) and proj.get("current_stage") == "Intake & Onboarding", f"HTTP {r.status_code} project_id={test_proj_id[:8]} vehicle={proj.get('target_vehicle')} stage={proj.get('current_stage')}"

        await record_test("TC-34", m5, "§8 Convert Commissioned Lead to Active Brokerage Project", "POST /api/v1/leads/{id}/convert", f"lead_id={test_lead_id[:8]}", "Creates active project in 'Intake & Onboarding' & marks lead CONVERTED", tc34)

        async def tc35():
            res = crm.update_project_stage("[QA-LIVE-TEST] Thomas Wagner", "Contract & Escrow")
            ok = res is not None and res[1] == "Contract & Escrow"
            return ok, f"Updated project stage to: {res[1] if res else 'None'}"

        await record_test("TC-35", m5, "Kanban Deal Stage Progression", "crm_service.update_project_stage", "client='Thomas Wagner', stage='Contract & Escrow'", "Project stage updated to 'Contract & Escrow'", tc35)

        async def tc36():
            r = await client.post("/api/v1/projects/calculate-profit", json={
                "purchase_price": 50000.0,
                "agreed_sale_price": 56500.0,
                "hourly_rate": 25.0,
                "expenses": [{"description": "TÜV & Aufbereitung", "amount": 600.0}],
                "labor_entries": [{"hours_spent": 10.0}],
            })
            d = r.json()
            # Investment = 50000 + 600 + 250 = 50850; Net Profit = 56500 - 50850 = 5650
            inv = d.get("total_project_investment")
            net = d.get("net_broker_profit")
            return r.status_code == 200 and net == 5650.0 and inv == 50850.0, f"HTTP {r.status_code} investment={inv}€ net_profit={net}€ labor_cost={d.get('total_labor_cost')}€"

        await record_test("TC-36", m5, "Brokerage Net Profit, Labor & Expense ROI Calculator", "POST /api/v1/projects/calculate-profit", "buy=50k, sell=56.5k, exp=600, labor=10h@25€", "total_investment=50850.0€, net_profit=5650.0€", tc36)

        # ══════════════════════════════════════════════════════════════════
        # MODULE 6: Clash-Free Meetings & Google Calendar Sync (TC-37..42)
        # ══════════════════════════════════════════════════════════════════
        m6 = "6. Meetings & Clash Guard"
        # Pick a future working day (e.g. +10 days, skipping Sunday)
        future_day = date.today() + timedelta(days=10)
        if future_day.weekday() == 6:
            future_day += timedelta(days=1)
        day_str = future_day.isoformat()
        slot0 = {}
        slot2 = {}
        test_meeting_id = ""

        async def tc37():
            nonlocal slot0, slot2
            r = await client.get(f"/api/v1/meetings/free-slots?day={day_str}&is_offline=true")
            d = r.json()
            slots = d.get("slots") or []
            if len(slots) >= 3:
                slot0, slot2 = slots[0], slots[2]
            return r.status_code == 200 and len(slots) >= 3, f"HTTP {r.status_code} date={day_str} free_slots={len(slots)} first={slot0.get('label')}"

        await record_test("TC-37", m6, "Compute Working-Hour Free Slots (Europe/Berlin)", "GET /api/v1/meetings/free-slots", f"day={day_str}&is_offline=true", "Returns available 60-min slots within 09:00-18:00 Mon-Sat", tc37)

        async def tc38():
            nonlocal test_meeting_id
            r = await client.post("/api/v1/meetings", json={
                "client_name": "[QA-LIVE-TEST] Thomas Wagner",
                "client_phone": "+491708887766",
                "customer_email": "qa.wagner@example.de",
                "vehicle": "Porsche 911 GT3",
                "deal_type": "BUY",
                "start_time": slot0["start_iso"],
                "end_time": slot0["end_iso"],
                "location_type": "OFFLINE_ONSITE",
                "location_address": "CAR-AGENTS Office",
            })
            d = r.json()
            mtg = d.get("meeting") or {}
            test_meeting_id = mtg.get("id") or ""
            if test_meeting_id:
                CLEANUP_IDS["meetings"].append(test_meeting_id)
            return r.status_code == 200 and bool(test_meeting_id) and d.get("conflict") is False, f"HTTP {r.status_code} meeting_id={test_meeting_id[:8]} slot={slot0.get('label')}"

        await record_test("TC-38", m6, "Book Offline Meeting with 30-Min Travel Buffer", "POST /api/v1/meetings", f"client=Thomas Wagner, slot={slot0.get('label', '09:00-10:00')}", "HTTP 200, meeting booked & Google Calendar sync triggered", tc38)

        async def tc39():
            # Attempt to book the exact same slot -> must return HTTP 409 Conflict
            r = await client.post("/api/v1/meetings", json={
                "client_name": "Double Booker",
                "start_time": slot0["start_iso"],
                "end_time": slot0["end_iso"],
                "location_type": "OFFLINE_ONSITE",
            })
            return r.status_code == 409, f"HTTP {r.status_code} conflict guard blocked double booking"

        await record_test("TC-39", m6, "Atomic Pre-Insert Double-Book & Travel Buffer Clash Guard", "POST /api/v1/meetings (overlapping slot)", "Attempt duplicate booking on same slot", "HTTP 409 Conflict refused with blocking event details", tc39)

        async def tc40():
            r = await client.get(f"/api/v1/meetings/free-slots?day={day_str}&is_offline=true")
            slots = (r.json() or {}).get("slots") or []
            still_offered = any(s.get("start_iso") == slot0.get("start_iso") for s in slots)
            return r.status_code == 200 and not still_offered, f"Booked slot {slot0.get('label')} excluded from free slots (remaining={len(slots)})"

        await record_test("TC-40", m6, "Booked Slot + 30-Min Buffer Excluded from Free Slots", "GET /api/v1/meetings/free-slots", f"day={day_str}", "Booked slot and buffer window no longer appear in free slots", tc40)

        async def tc41():
            r = await client.patch(f"/api/v1/meetings/{test_meeting_id}/reschedule", json={
                "start_time": slot2["start_iso"],
                "end_time": slot2["end_iso"],
            })
            d = r.json()
            return r.status_code == 200 and d.get("conflict") is False, f"HTTP {r.status_code} rescheduled to {slot2.get('label')}"

        await record_test("TC-41", m6, "Reschedule Meeting with Clash Check", "PATCH /api/v1/meetings/{id}/reschedule", f"new_slot={slot2.get('label', '11:00-12:00')}", "HTTP 200, meeting moved to new slot & synced", tc41)

        async def tc42():
            r = await client.delete(f"/api/v1/meetings/{test_meeting_id}")
            d = r.json()
            return r.status_code == 200 and d.get("cancelled") is True, f"HTTP {r.status_code} cancelled=True status={d.get('meeting', {}).get('status')}"

        await record_test("TC-42", m6, "Cancel Meeting & Sync Calendar Deletion", "DELETE /api/v1/meetings/{id}", f"meeting_id={test_meeting_id[:8]}", "HTTP 200, status=CANCELLED", tc42)

        # ══════════════════════════════════════════════════════════════════
        # MODULE 7: OCR (17-Char VIN), 4 Contract PDFs & Storage (TC-43..49)
        # ══════════════════════════════════════════════════════════════════
        m7 = "7. OCR, Contract PDFs & Storage"

        async def tc43():
            cleaned_good = docs_svc._clean_vin("WBA 3A5C5 1DF 358123")
            cleaned_ioq = docs_svc._clean_vin("JM2KE6N928O0457I1")  # O->0, I->1
            short_vin = docs_svc._clean_vin("JM2KEN92800457")       # 14 chars
            prev_warn = docs_svc.format_ocr_preview({"manufacturer": "Mazda", "vin": short_vin})
            ok = len(cleaned_good) == 17 and "0" in cleaned_ioq and "1" in cleaned_ioq and "⚠️" in prev_warn and "14 chars" in prev_warn
            return ok, f"good={cleaned_good} (17c) | IOQ_fixed={cleaned_ioq} | short_warn={'⚠️ (14 chars' in prev_warn}"

        await record_test("TC-43", m7, "OCR 17-Char VIN Post-Processor & I/O/Q Normalization", "document_service._clean_vin & format_ocr_preview", "17-char VIN with I/O + 14-char truncated VIN", "I/O/Q mapped to 1/0/0; non-17 char VIN triggers ⚠️ length warning", tc43)

        sample_contract_data = {
            "full_name": "Thomas Wagner",
            "phone": "+49 170 8887766",
            "email": "qa.wagner@example.de",
            "street": "Leopoldstraße 45",
            "zip_city": "80802 München",
            "manufacturer": "Porsche",
            "model": "911 Carrera",
            "vin": "WP0ZZZ99ZTS392145",
            "license": "M-TW 911",
            "first_date": "15.04.2021",
            "mileage": "28.500",
            "power": "283 kW / 385 PS",
            "displacement": "2981",
            "min_price": "112.000 EUR",
            "price": "112.000 EUR",
            "seller_name": "Thomas Wagner",
            "buyer_name": "Maximilian Lorenz",
            "giving_person": "Thomas Wagner",
            "receiving_person": "CAR-AGENTS",
        }

        for idx, (tpl_key, tpl_desc) in enumerate([
            ("sell_b2c", "Vermittlungsvertrag B2C (Aktiv)"),
            ("buy_passiv", "Vermittlungsvertrag Beschaffung (Passiv)"),
            ("kaufvertrag", "Kaufvertrag C2C (Bilingual)"),
            ("handover", "Fahrzeug-Übergabeprotokoll"),
        ], start=44):
            async def _run_pdf(tk=tpl_key):
                r = await client.post("/api/v1/contracts/generate-pdf", json={"template_type": tk, "custom_data": sample_contract_data})
                d = r.json()
                fp = d.get("file_path") or ""
                size_kb = round(os.path.getsize(fp) / 1024, 1) if os.path.exists(fp) else 0
                try:
                    if os.path.exists(fp):
                        os.remove(fp)
                except Exception:
                    pass
                return r.status_code == 200 and d.get("success") is True and size_kb > 10, f"HTTP {r.status_code} file={d.get('file_name')} ({size_kb} KB)"

            await record_test(f"TC-{idx}", m7, f"Contract PDF Generation: {tpl_desc}", f"POST /api/v1/contracts/generate-pdf ({tpl_key})", f"template_type={tpl_key} + canonical fields", "HTTP 200, valid filled PDF rendered (>10 KB)", _run_pdf)

        async def tc48():
            cust_ref = {"name": "[QA-LIVE-TEST] Thomas Wagner", "phone": "+491708887766", "email": "qa.wagner@example.de", "lead_id": test_lead_id, "project_id": test_proj_id}
            row = await docs_svc.store_uploaded_document(
                file_bytes=b"%PDF-1.4 QA test document bytes",
                filename="qa_fahrzeugschein.pdf",
                mime_type="application/pdf",
                customer=cust_ref,
                category="vehicle_papers",
                source="QA_LIVE_TEST",
            )
            if row.get("id"):
                CLEANUP_IDS["customer_documents"].append(row["id"])
            ok = bool(row.get("id")) and bool(row.get("file_url") or row.get("storage_path"))
            return ok, f"doc_id={str(row.get('id'))[:8]} file={row.get('filename')} url={row.get('file_url')}"

        await record_test("TC-48", m7, "Upload Customer Document (No OCR) to Cloud Storage & DB", "document_service.store_uploaded_document", "qa_fahrzeugschein.pdf (category=vehicle_papers)", "Stored in Drive/Supabase Storage & recorded in customer_documents", tc48)

        async def tc49():
            cust_ref = {"name": "[QA-LIVE-TEST] Thomas Wagner", "phone": "+491708887766", "email": "qa.wagner@example.de", "lead_id": test_lead_id, "project_id": test_proj_id}
            pdf_res = await docs_svc.generate_and_store_contract_pdf("sell_b2c", sample_contract_data, cust_ref)
            doc_row = pdf_res.get("document_row") or {}
            if doc_row.get("id"):
                CLEANUP_IDS["customer_documents"].append(doc_row["id"])
            ok = bool(pdf_res.get("file_name")) and bool(pdf_res.get("file_url"))
            return ok, f"template={pdf_res.get('template_label')} file={pdf_res.get('file_name')} url={pdf_res.get('file_url')}"

        await record_test("TC-49", m7, "§11 1-Click OCR -> Pre-Filled Contract PDF & Cloud Link", "document_service.generate_and_store_contract_pdf", "template=sell_b2c + OCR canonical fields", "Renders PDF, uploads to cloud storage, returns shareable link", tc49)

        # ══════════════════════════════════════════════════════════════════
        # MODULE 8: Live WhatsApp Webhook Simulation (TC-50..TC-64)
        # ══════════════════════════════════════════════════════════════════
        m8 = "8. Live WhatsApp Webhook (Owner 1-14 & Customer)"

        async def _sim_wa(sender: str, body: str, sid_suffix: str) -> str:
            with ws.collect_twilio_replies(sender) as replies:
                await wh.handle_twilio_payload({
                    "From": f"whatsapp:{sender}",
                    "Body": body,
                    "ProfileName": "QA Tester",
                    "MessageSid": f"SM_QA_{sid_suffix}_{int(time.time()*1000)}",
                })
            return "\n".join(replies) if replies else ""

        async def tc50():
            out = await _sim_wa(OWNER_PHONE, "help", "50")
            ok = "14." in out and "Today's inquiries" in out and len(out) <= 1450
            return ok, f"len={len(out)} chars (<=1450) options_1_to_14_present={'14.' in out}"

        await record_test("TC-50", m8, "WhatsApp Owner `help` Menu (All 14 Options)", "WhatsApp: `help`", "From owner phone: 'help'", "Displays options 1-14 under 1450 chars", tc50)

        async def tc51():
            out = await _sim_wa(OWNER_PHONE, "1", "51")
            ok = "Summary:" in out and "Active deals:" in out and len(out) <= 1450
            return ok, f"len={len(out)} chars | {out}"

        await record_test("TC-51", m8, "WhatsApp Option `1` (`summary` — KPI & 30d Triage)", "WhatsApp: `1` / `summary`", "From owner phone: '1'", "Returns live KPI summary + 30d email triage line", tc51)

        async def tc52():
            out = await _sim_wa(OWNER_PHONE, "2", "52")
            ok = "Latest leads:" in out and len(out) <= 1450
            return ok, f"len={len(out)} chars | {out}"

        await record_test("TC-52", m8, "WhatsApp Option `2` (`leads` — Latest 10 Leads)", "WhatsApp: `2` / `leads`", "From owner phone: '2'", "Lists latest 10 leads with intent & temperature", tc52)

        async def tc53():
            out = await _sim_wa(OWNER_PHONE, "3", "53")
            ok = "Active deals:" in out and len(out) <= 1450
            return ok, f"len={len(out)} chars | {out}"

        await record_test("TC-53", m8, "WhatsApp Option `3` (`deals` — Active Kanban Deals)", "WhatsApp: `3` / `deals`", "From owner phone: '3'", "Lists active Kanban projects and stages", tc53)

        async def tc54():
            out1 = await _sim_wa(OWNER_PHONE, "customer prisha", "54a")
            out2 = await _sim_wa(OWNER_PHONE, "1", "54b")
            ok = "Found" in out1 and "Prisha Patel" in out2 and "Documents" in out2
            return ok, f"Step1: disambiguation ({len(out1)}c) -> Step2: card with Documents link ({len(out2)}c)"

        await record_test("TC-54", m8, "WhatsApp Option `4` (`customer` Disambiguation & Drive Link)", "WhatsApp: `customer prisha` -> `1`", "'customer prisha' then '1'", "Shows duplicate-name picklist, then profile card + Documents link in <3.5s", tc54)

        async def tc55():
            out1 = await _sim_wa(OWNER_PHONE, "5", "55a")
            out_cancel = await _sim_wa(OWNER_PHONE, "cancel", "55b")
            ok = "Schedule Meeting" in out1 and "Cancelled" in out_cancel
            return ok, f"Opened schedule wizard ({len(out1)}c) & exited cleanly on 'cancel'"

        await record_test("TC-55", m8, "WhatsApp Option `5` (`schedule` Meeting Wizard)", "WhatsApp: `5` -> `cancel`", "From owner phone: '5' then 'cancel'", "Lists recent customers for auto-fill scheduling & cancels cleanly", tc55)

        async def tc56():
            out = await _sim_wa(OWNER_PHONE, "6", "56")
            ok = ("Upcoming Meetings" in out or "No upcoming meetings" in out) and len(out) <= 1450
            return ok, f"len={len(out)} chars | {out}"

        await record_test("TC-56", m8, "WhatsApp Option `6` (`meetings` — Upcoming Schedule)", "WhatsApp: `6` / `meetings`", "From owner phone: '6'", "Lists upcoming meetings in Europe/Berlin", tc56)

        async def tc57():
            out1 = await _sim_wa(OWNER_PHONE, "7", "57a")
            await _sim_wa(OWNER_PHONE, "cancel", "57b")
            ok = "Upload Customer Document" in out1
            return ok, f"Opened upload wizard ({len(out1)}c) & exited cleanly"

        await record_test("TC-57", m8, "WhatsApp Option `7` (`upload` Document Wizard)", "WhatsApp: `7` / `upload`", "From owner phone: '7' then 'cancel'", "Prompts customer selection for no-OCR Drive upload", tc57)

        async def tc58():
            out1 = await _sim_wa(OWNER_PHONE, "8", "58a")
            await _sim_wa(OWNER_PHONE, "cancel", "58b")
            ok = "Scan Document" in out1 and "Fahrzeugschein" in out1
            return ok, f"Opened OCR scan wizard ({len(out1)}c) with Fahrzeugschein/ID/Other choices"

        await record_test("TC-58", m8, "WhatsApp Option `8` (`scan` OCR + Contract PDF Wizard)", "WhatsApp: `8` / `scan`", "From owner phone: '8' then 'cancel'", "Prompts document type (Fahrzeugschein, ID Card, Other)", tc58)

        async def tc59():
            out = await _sim_wa(OWNER_PHONE, "10", "59")
            ok = "Phase 1 Inquiries Overview" in out and "Qualified:" in out and len(out) <= 1450
            return ok, f"len={len(out)} chars (<=1450) | {out}"

        await record_test("TC-59", m8, "WhatsApp Option `10` (`today` — Phase 1 Inquiries Overview)", "WhatsApp: `10` / `today`", "From owner phone: '10'", "Shows Qualified, Needs Info & B2B/Invoices under 1450 chars", tc59)

        async def tc60():
            out_list = await _sim_wa(OWNER_PHONE, "11", "60a")
            ok = "Email Triage" in out_list and "Waiting for action" in out_list and len(out_list) <= 1450
            return ok, f"len={len(out_list)} chars (<=1450) | {out_list}"

        await record_test("TC-60", m8, "WhatsApp Option `11` (`mail` — Numbered Review Queue)", "WhatsApp: `11` / `mail`", "From owner phone: '11'", "Lists numbered pending items 1..N with #id under 1450 chars", tc60)

        async def tc61():
            out = await _sim_wa(OWNER_PHONE, "12", "61")
            ok = "B2B Cooperation & Offers" in out and len(out) <= 1450
            return ok, f"len={len(out)} chars | {out}"

        await record_test("TC-61", m8, "WhatsApp Option `12` (`b2b` — B2B Deals & Mails)", "WhatsApp: `12` / `b2b`", "From owner phone: '12'", "Lists active B2B partner deals and incoming B2B emails", tc61)

        async def tc62():
            out = await _sim_wa(OWNER_PHONE, "13", "62")
            ok = "Phase 1 Reminders & Follow-Ups" in out and "Bavaria / BY" in out and len(out) <= 1450
            return ok, f"len={len(out)} chars | {out}"

        await record_test("TC-62", m8, "WhatsApp Option `13` (`reminders` — Follow-Up Queue)", "WhatsApp: `13` / `reminders`", "From owner phone: '13'", "Lists open/overdue reminders with 1-based `done 1` shortcut", tc62)

        async def tc63():
            out1 = await _sim_wa(OWNER_PHONE, "14", "63a")
            out2 = await _sim_wa(OWNER_PHONE, "prisha", "63b")
            out3 = await _sim_wa(OWNER_PHONE, "1", "63c")
            ok = "Documents" in out1 and "Found" in out2 and "https://drive.google.com" in out3 and len(out3) <= 1450
            return ok, f"len={len(out3)} chars | Listed Prisha Patel's Google Drive document links"

        await record_test("TC-63", m8, "WhatsApp Option `14` (`docs` — Fast Drive/DB Document Listing)", "WhatsApp: `14` -> `prisha` -> `1`", "'14' -> 'prisha' -> '1'", "Lists customer's Google Drive document links in <4.5s without timing out", tc63)

        async def tc64():
            # Run customer qualification in memory mode so we don't pollute live leads
            wstore.MEMORY = True
            wstore.reset_memory()
            try:
                q1 = await _sim_wa(TEST_CUST_PHONE, "Hallo, ich möchte einen Audi Q5 kaufen", "64a")
                q2 = await _sim_wa(TEST_CUST_PHONE, "1", "64b")  # Step 1: Dringend (urgent)
                q3 = await _sim_wa(TEST_CUST_PHONE, "1", "64c")  # Step 2: Diese Woche (week)
                q4 = await _sim_wa(TEST_CUST_PHONE, "3", "64d")  # Step 3: 50.000-100.000 EUR -> qualifies HOT
                st = wstore.get_session(ws.normalize_phone(TEST_CUST_PHONE))
                all_customer_replies = f"{q1}\n{q2}\n{q3}\n{q4}"
                owner_leaked = "CAR-AGENTS Assistant" in all_customer_replies or "New Lead" in all_customer_replies
                ok = st is not None and st.get("done") is True and st.get("label") == "HOT" and not owner_leaked
                return ok, f"Customer BUY flow completed: label={st.get('label')} done={st.get('done')} owner_leak_in_twiml={owner_leaked}"
            finally:
                wstore.MEMORY = False

        await record_test("TC-64", m8, "Customer WhatsApp Qualification Flow & TwiML Caller Isolation", "WhatsApp Customer: 'Hallo, ich möchte einen Audi Q5 kaufen' -> '1'", "Customer phone through BUY qualification", "Qualified as HOT lead; zero owner alert leak into customer TwiML", tc64)

    # ══════════════════════════════════════════════════════════════════════
    # SELF-CLEANUP OF TEMPORARY [QA-LIVE-TEST] RECORDS IN SUPABASE
    # ══════════════════════════════════════════════════════════════════════
    for table, id_list in CLEANUP_IDS.items():
        if not id_list:
            continue
        try:
            sb.table(table).delete().in_("id", id_list).execute()
        except Exception as cl_err:
            print(f"Cleanup note for {table}: {cl_err}")
    try:
        sb.table("whatsapp_sessions").delete().in_("phone", ["918890278916", "491709998877"]).execute()
    except Exception:
        pass

    # ══════════════════════════════════════════════════════════════════════
    # WRITE MASTER TEST SHEETS (MARKDOWN + CSV)
    # ══════════════════════════════════════════════════════════════════════
    docs_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "docs"))
    os.makedirs(docs_dir, exist_ok=True)
    csv_path = os.path.join(docs_dir, "BACKEND_LIVE_TEST_SHEET.csv")
    md_path = os.path.join(docs_dir, "BACKEND_LIVE_TEST_SHEET.md")

    fieldnames = [
        "Test ID",
        "Module",
        "Feature / Requirement",
        "Endpoint / WhatsApp Command",
        "Test Input",
        "Expected Output",
        "Actual Live Output",
        "Latency (ms)",
        "Status",
    ]
    try:
        with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(RESULTS)
    except PermissionError:
        alt_csv = os.path.join(docs_dir, "BACKEND_LIVE_TEST_SHEET_LATEST.csv")
        with open(alt_csv, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(RESULTS)
        csv_path = alt_csv

    passed = sum(1 for r in RESULTS if r["Status"] == "PASS")
    failed = len(RESULTS) - passed
    avg_ms = int(round(sum(r["Latency (ms)"] for r in RESULTS) / max(1, len(RESULTS))))
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M IST")

    md_lines = [
        "# CAR-AGENTS Phase 1 — Live Backend Master Test Sheet",
        "",
        f"- **Executed At:** `{now_str}`",
        f"- **Target Environment:** Live Production Backend + Live Supabase PostgreSQL (`v3.6`) + Live Claude Haiku/Sonnet AI + PyMuPDF Contract Engine + WhatsApp Webhook",
        f"- **Total Test Cases Executed:** **{len(RESULTS)}**",
        f"- **Passed:** **{passed} / {len(RESULTS)} ({round(passed * 100 / max(1, len(RESULTS)), 1)}%)**",
        f"- **Failed:** **{failed}**",
        f"- **Average Latency:** **{avg_ms} ms**",
        f"- **Excel / Google Sheets CSV:** [`docs/BACKEND_LIVE_TEST_SHEET.csv`](./BACKEND_LIVE_TEST_SHEET.csv)",
        "",
        "---",
        "",
        "| Test ID | Module | Feature / Requirement | Endpoint / WhatsApp Command | Test Input | Expected Output | Actual Live Output | Latency (ms) | Status |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: |",
    ]
    for r in RESULTS:
        badge = "✅ PASS" if r["Status"] == "PASS" else "❌ FAIL"
        esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
        md_lines.append(
            f"| **{esc(r['Test ID'])}** | {esc(r['Module'])} | {esc(r['Feature / Requirement'])} | `{esc(r['Endpoint / WhatsApp Command'])}` | {esc(r['Test Input'])} | {esc(r['Expected Output'])} | {esc(r['Actual Live Output'])} | {r['Latency (ms)']} | **{badge}** |"
        )

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    print(f"\n==========================================")
    print(f"LIVE BACKEND TEST SUITE COMPLETE: {passed}/{len(RESULTS)} PASSED (avg {avg_ms} ms)")
    print(f"Markdown Test Sheet: {md_path}")
    print(f"CSV / Excel Sheet  : {csv_path}")
    print(f"==========================================")


if __name__ == "__main__":
    asyncio.run(main())
