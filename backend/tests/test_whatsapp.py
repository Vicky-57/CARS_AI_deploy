"""
test_whatsapp.py - offline tests for the WhatsApp channel (no Meta, no Twilio, no Supabase).

Run:  python backend/tests/test_whatsapp.py
  or: pytest backend/tests/test_whatsapp.py -q
"""
import asyncio
import hashlib
import hmac
import os
import sys
from datetime import date, datetime, time, timedelta, timezone

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from config import settings
from app.services import crm_service as crm
from app.services import document_service as docs
from app.services import meeting_service as ms
from app.services import whatsapp_flow as flow
from app.services import whatsapp_handler as handler
from app.services import whatsapp_owner as owner
from app.services import whatsapp_service as wa
from app.services import whatsapp_store as store

OWNER = "491700000001"
CUSTOMER = "491700000002"


def setup_module(_=None):
    settings.WHATSAPP_DRY_RUN = True
    settings.WHATSAPP_OWNER_PHONES = OWNER
    settings.WHATSAPP_APP_SECRET = ""
    settings.TWILIO_CONTENT_ENABLED = False
    store.MEMORY = True
    reset()


def reset():
    store.reset_memory()
    wa.OUTBOX.clear()


def text_msg(sender, body, mid):
    return {"id": mid, "from": sender, "type": "text", "text": {"body": body}}


def button_msg(sender, bid, title, mid):
    return {
        "id": mid,
        "from": sender,
        "type": "interactive",
        "interactive": {"type": "button_reply", "button_reply": {"id": bid, "title": title}},
    }


def run(coro):
    return asyncio.run(coro)


def sent_to(phone):
    return [m for m in wa.OUTBOX if m["to"] == phone]


def body_of(m):
    if m["type"] == "text":
        return m["text"]["body"]
    return m["interactive"]["body"]["text"]


# ─── Pure qualification flow ──────────────────────────────────────────────

def test_language_and_intent_detection():
    assert flow.detect_language("Hallo, ich möchte ein Auto kaufen") == "de"
    assert flow.detect_language("Hello, I want to buy a car") == "en"
    assert flow.detect_intent("Ich suche einen Audi A6") == "BUY"
    assert flow.detect_intent("Ich möchte mein Auto verkaufen") == "SELL"
    assert flow.detect_intent("Ich möchte meinen Audi verkaufen und einen BMW suchen") == "SELL_AND_SOURCE"
    assert flow.detect_intent("Ist der BMW M4 noch verfügbar? Besichtigung morgen?") == "ADVERTISED_BUYER"
    assert flow.detect_intent("Hallo") is None


def test_scoring_table():
    assert flow.score({"intent": "BUY", "answers": {"buy_timeframe": "week"}}) == "HOT"
    assert flow.score({"intent": "BUY", "answers": {"buy_timeframe": "month"}}) == "WARM"
    assert flow.score({"intent": "BUY", "answers": {"buy_timeframe": "looking"}}) == "COLD"
    assert flow.score({"intent": "SELL", "answers": {"sell_timeframe": "quick"}}) == "HOT"
    assert flow.score({"intent": "SELL", "answers": {"sell_timeframe": "valuation"}}) == "COLD"
    assert flow.score({"intent": "ADVERTISED_BUYER", "answers": {}}) == "HOT"
    assert flow.score({"intent": "SELL_AND_SOURCE", "answers": {}}) == "HOT"
    assert flow.score({"intent": "OTHER", "answers": {}}) == "COLD"


def test_buy_flow_hot_via_numbers():
    # §5 Sourcing: Vehicle/Use -> Timeframe -> Location -> Callback (NO mandatory Budget!)
    s = flow.new_state("Hallo, ich suche einen BMW")
    assert s["step"] == flow.STEP_BUY_VEHICLE
    s, p = flow.handle_input(s, text="BMW X5 SUV für Familie, ca. 55.000 EUR")
    assert s["step"] == flow.STEP_BUY_TIMEFRAME
    assert s["answers"].get("voluntary_budget") == "55.000 EUR"
    s, p = flow.handle_input(s, text="1")   # Sofort / diese Woche
    assert s["step"] == flow.STEP_BUY_LOCATION
    s, p = flow.handle_input(s, text="München")
    assert s["step"] == flow.STEP_CALLBACK
    s, p = flow.handle_input(s, text="Anruf ab 16 Uhr")
    assert s["done"] and s["label"] == "HOT"
    assert len(p["buttons"] or []) == 0


def test_invalid_answer_repeats_question():
    s = flow.new_state("Hallo")
    assert s["step"] == flow.STEP_INTENT
    s2, p = flow.handle_input(s, text="keine ahnung")
    assert s2["step"] == flow.STEP_INTENT and p["buttons"]


def test_sell_flow_free_text():
    # §3 Seller: Vehicle -> Timeframe -> Location -> Callback (no mandatory price)
    s = flow.new_state("I want to sell my car")
    assert s["step"] == flow.STEP_SELL_VEHICLE
    s, _ = flow.handle_input(s, text="Audi A4 2019")
    assert s["step"] == flow.STEP_SELL_TIMEFRAME
    s, _ = flow.handle_input(s, reply_id="quick")
    assert s["step"] == flow.STEP_SELL_LOCATION
    s, _ = flow.handle_input(s, text="Ingolstadt")
    assert s["step"] == flow.STEP_CALLBACK
    s, _ = flow.handle_input(s, text="WhatsApp after 17:00")
    assert s["done"] and s["label"] == "HOT" and s["answers"]["vehicle"] == "Audi A4 2019"


def test_advertised_buyer_and_combined_sell_source_flows():
    # §4 Advertised Buyer: fast 1-step (NO checklist) -> HOT
    s_adv = flow.new_state("Ist der Porsche 911 noch verfügbar?")
    assert s_adv["intent"] == "ADVERTISED_BUYER" and s_adv["step"] == flow.STEP_ADV_DETAILS
    s_adv, _ = flow.handle_input(s_adv, text="Porsche 911 Carrera, Besichtigung morgen 14 Uhr, biete 95.000 EUR")
    assert s_adv["done"] and s_adv["label"] == "HOT"

    # §6 Combined Sell + Source: 2 steps -> HOT
    s_comb = flow.new_state("Ich möchte meinen Audi A6 verkaufen und einen BMW X5 suchen")
    assert s_comb["intent"] == "SELL_AND_SOURCE" and s_comb["step"] == flow.STEP_COMB_VEHICLES
    s_comb, _ = flow.handle_input(s_comb, text="Verkauf: Audi A6 2020 | Suche: BMW X5 ab 2022")
    assert s_comb["step"] == flow.STEP_COMB_TIMING
    s_comb, _ = flow.handle_input(s_comb, text="Zuerst Verkauf, dann Kauf; Anruf ab 15 Uhr")
    assert s_comb["done"] and s_comb["label"] == "HOT"


# ─── Whole channel & TwiML caller isolation ───────────────────────────────

def test_customer_qualification_and_owner_alert():
    reset()
    run(handler.handle_message(text_msg(CUSTOMER, "Hallo, ich suche einen Audi RS6", "m1"), "Max Muster"))
    first = sent_to(CUSTOMER)[-1]
    assert "speichern" in body_of(first)
    run(handler.handle_message(text_msg(CUSTOMER, "Audi RS6 Avant für Langstrecke", "m2")))
    run(handler.handle_message(button_msg(CUSTOMER, "week", "Sofort / diese Woche", "m3")))
    run(handler.handle_message(text_msg(CUSTOMER, "München", "m4")))
    run(handler.handle_message(text_msg(CUSTOMER, "Telefon ab 17 Uhr", "m5")))

    alert = sent_to(OWNER)[-1]
    assert "HOT" in body_of(alert) and "Max Muster" in body_of(alert)
    assert alert["type"] == "text"  # Clean alert: no footer buttons attached!
    lead = store.find_lead_by_phone(CUSTOMER)
    assert lead["channel"] == "WHATSAPP" and lead["intent"] == "BUY_INTENT" and lead["lead_label"] == "HOT"
    assert lead["label"] == "Hot" and len(lead["qualification_answers"]) >= 3 and lead["label_reason"]


def test_twiml_caller_isolation_prevents_owner_leak():
    reset()
    store._mem_leads["l1"] = {"id": "l1", "name": "Prisha Patel", "phone": CUSTOMER, "channel": "WHATSAPP"}
    store.save_session(CUSTOMER, {"mode": "qualify", "done": True, "lang": "de"})

    with wa.collect_twilio_replies(target_phone=CUSTOMER) as replies:
        run(handler.handle_twilio_payload({
            "MessageSid": "TW1",
            "From": f"whatsapp:+{CUSTOMER}",
            "ProfileName": "Prisha Patel",
            "Body": "Hallo! Können Sie helfen?",
        }))
    assert len(replies) == 1
    assert "Vielen Dank" in replies[0]
    assert "Prisha Patel (+49" not in replies[0]


def test_twilio_button_payload_is_parsed():
    reset()
    run(handler.handle_twilio_payload({
        "MessageSid": "TB1",
        "From": f"whatsapp:+{CUSTOMER}",
        "ProfileName": "Max",
        "Body": "Hallo",
    }))
    run(handler.handle_twilio_payload({
        "MessageSid": "TB2",
        "From": f"whatsapp:+{CUSTOMER}",
        "ProfileName": "Max",
        "Body": "Fahrzeug suchen",
        "ButtonPayload": "buy",
    }))
    st = store.get_session(CUSTOMER)
    assert st["step"] == flow.STEP_BUY_VEHICLE and st["answers"]["intent"] == "buy"


def test_duplicate_webhook_delivery_is_ignored():
    reset()
    m = text_msg(CUSTOMER, "Ich möchte kaufen", "dup1")
    run(handler.handle_message(m, "A"))
    n = len(wa.OUTBOX)
    run(handler.handle_message(m, "A"))
    assert len(wa.OUTBOX) == n


# ─── Owner commands, no footers, Help menu & Number guard ─────────────────

def test_owner_commands_no_footer_and_help_menu():
    reset()
    store._mem_projects.append({
        "id": "p1", "client_name": "Müller", "client_phone": "+49170111222",
        "target_vehicle": "Audi RS6", "current_stage": "Intake & Onboarding", "status": "ACTIVE",
    })
    run(handler.handle_message(text_msg(OWNER, "deals", "o1")))
    last_deals = sent_to(OWNER)[-1]
    assert last_deals["type"] == "text" and "Müller" in body_of(last_deals)

    # `help` is the ONLY menu with buttons
    run(handler.handle_message(text_msg(OWNER, "help", "o2")))
    help_msg = sent_to(OWNER)[-1]
    assert help_msg["type"] == "interactive" and "Help" in body_of(help_msg)

    # Replying '3' right after help executes 'deals'
    run(handler.handle_message(text_msg(OWNER, "3", "o2b")))
    assert "Müller" in body_of(sent_to(OWNER)[-1]) and sent_to(OWNER)[-1]["type"] == "text"

    # A customer typing "deals" must NOT receive CRM data
    run(handler.handle_message(text_msg(CUSTOMER, "deals", "c1"), "Eve"))
    assert all("Müller" not in body_of(m) for m in sent_to(CUSTOMER))


def test_owner_qualification_flow_not_hijacked_by_numbers():
    reset()
    run(handler.handle_message(text_msg(OWNER, "Hallo, ich möchte ein Auto kaufen", "q0"), "Founder"))
    run(handler.handle_message(text_msg(OWNER, "BMW X5 Kombi", "q1"), "Founder"))
    run(handler.handle_message(text_msg(OWNER, "1", "q2"), "Founder"))
    st = store.get_session(OWNER)
    assert st["mode"] == "qualify" and st["step"] == flow.STEP_BUY_LOCATION


# ─── Customer search & duplicate-name disambiguation ──────────────────────

def test_customer_search_disambiguation_phone_and_email():
    reset()
    store._mem_leads["la"] = {
        "id": "la", "name": "Prisha Patel", "phone": "+491701111111",
        "email": "prisha.a@example.de", "intent": "BUY_INTENT", "status": "NEW", "model": "BMW M4",
    }
    store._mem_leads["lb"] = {
        "id": "lb", "name": "Prisha Patel", "phone": "+919265299636",
        "email": "prisha.b@example.de", "intent": "SELL_INTENT", "status": "QUALIFIED", "model": "Porsche 911",
    }

    # Ambiguous name -> interactive picklist
    run(handler.handle_message(text_msg(OWNER, "customer Prisha", "cs1")))
    pick_msg = sent_to(OWNER)[-1]
    assert pick_msg["type"] == "interactive" and "Found 2" in body_of(pick_msg)

    # Pick option 2 -> shows second Prisha card
    run(handler.handle_message(text_msg(OWNER, "2", "cs2")))
    card = sent_to(OWNER)[-1]
    assert "9265299636" in body_of(card) or "1701111111" in body_of(card)

    # Direct filter by phone or email returns 1 card immediately (plain text)
    run(handler.handle_message(text_msg(OWNER, "customer 919265299636", "cs3")))
    direct_phone = sent_to(OWNER)[-1]
    assert direct_phone["type"] == "text" and "Porsche 911" in body_of(direct_phone)

    run(handler.handle_message(text_msg(OWNER, "customer prisha.a@example.de", "cs4")))
    direct_email = sent_to(OWNER)[-1]
    assert direct_email["type"] == "text" and "BMW M4" in body_of(direct_email)


# ─── Meetings: free slots, offline travel buffer, clash prevention ────────

def _next_mon_to_sat() -> date:
    d = datetime.now(ms.BERLIN_TZ).date() + timedelta(days=2)
    while d.weekday() not in ms.WORK_DAYS:
        d += timedelta(days=1)
    return d


def test_meeting_free_slots_and_clash_guard():
    reset()
    target_day = _next_mon_to_sat()
    now_fixed = datetime.combine(target_day - timedelta(days=1), time(8, 0), tzinfo=ms.BERLIN_TZ).astimezone(timezone.utc)

    # Book 10:00–11:00 Berlin offline
    s_utc = datetime.combine(target_day, time(10, 0), tzinfo=ms.BERLIN_TZ).astimezone(timezone.utc)
    e_utc = s_utc + timedelta(hours=1)
    r1 = ms.create_meeting(
        client_name="Prisha Patel",
        start_utc=s_utc,
        end_utc=e_utc,
        client_phone="+919265299636",
        vehicle="Porsche 911",
        deal_type="SELL",
        location_type="OFFLINE_ONSITE",
        include_outlook=False,
    )
    assert not r1["conflict"]

    # Double-booking 10:30–11:30 MUST be refused; 09:00–10:00 offline also clashes due to 30m buffer
    clash = ms.create_meeting(
        client_name="Someone Else",
        start_utc=datetime.combine(target_day, time(9, 0), tzinfo=ms.BERLIN_TZ).astimezone(timezone.utc),
        end_utc=datetime.combine(target_day, time(10, 0), tzinfo=ms.BERLIN_TZ).astimezone(timezone.utc),
        location_type="OFFLINE_ONSITE",
        include_outlook=False,
    )
    assert clash["conflict"] is True

    # Free slots should omit 09:00, 10:00, 11:00 (11:30–12:30 is free!)
    slots = ms.get_free_slots(target_day, now_utc=now_fixed, include_outlook=False)
    times = {s["time"] for s in slots}
    assert "09:00" not in times and "10:00" not in times and "11:00" not in times
    assert "11:30" in times and "12:00" in times


def test_whatsapp_schedule_autofills_customer_and_books():
    reset()
    store._mem_leads["l_sched"] = {
        "id": "l_sched", "name": "Carlos Perez", "phone": "+491709998887",
        "intent": "BUY_INTENT", "manufacturer": "BMW", "model": "M4", "address": "Hauptstr. 5, Berlin",
    }
    run(handler.handle_message(text_msg(OWNER, "schedule +491709998887", "sch1")))
    date_prompt = sent_to(OWNER)[-1]
    assert "Carlos Perez" in body_of(date_prompt) and "BMW M4" in body_of(date_prompt) and "BUY" in body_of(date_prompt)

    # Pick day 2 (tomorrow or day after), slot 1, offline, customer address, confirm
    run(handler.handle_message(text_msg(OWNER, "2", "sch2")))
    run(handler.handle_message(text_msg(OWNER, "1", "sch3")))
    run(handler.handle_message(text_msg(OWNER, "1", "sch4")))   # Offline
    run(handler.handle_message(text_msg(OWNER, "1", "sch5")))   # Saved address
    run(handler.handle_message(text_msg(OWNER, "1", "sch6")))   # Confirm
    done_msg = sent_to(OWNER)[-1]
    assert "Meeting Booked" in body_of(done_msg) and len(store._mem_meetings) == 1
    assert store._mem_meetings[0]["deal_type"] == "BUY" and store._mem_meetings[0]["vehicle"] == "BMW M4"

    # Cancel meeting via WhatsApp frees slot
    run(handler.handle_message(text_msg(OWNER, "meetings", "sch7")))
    assert "Carlos Perez" in body_of(sent_to(OWNER)[-1])
    run(handler.handle_message(text_msg(OWNER, "cancel meeting", "sch8")))
    run(handler.handle_message(text_msg(OWNER, "1", "sch9")))
    assert "Cancelled meeting" in body_of(sent_to(OWNER)[-1])
    assert store._mem_meetings[0]["status"] == "CANCELLED"


def test_unprompted_owner_file_offers_upload_or_scan_router():
    reset()
    run(handler.handle_message({"id": "unf1", "from": OWNER, "type": "image", "image": {"id": "MEDIA_U", "mime_type": "image/jpeg"}}))
    route_msg = sent_to(OWNER)[-1]
    assert route_msg["type"] == "interactive" and "Upload" in body_of(route_msg) or route_msg["interactive"]
    run(handler.handle_message(text_msg(OWNER, "1", "unf2")))  # Pick Upload Document
    assert store.get_session(OWNER)["mode"] == "owner_upload"


# ─── Document Upload vs OCR Separation ────────────────────────────────────

def test_upload_stores_without_ocr_and_scan_parses_to_templates():
    reset()
    store._mem_leads["l_doc"] = {"id": "l_doc", "name": "Anna Weber", "phone": "+491705556667", "intent": "SELL_INTENT"}
    store._mem_projects.append({"id": "p_doc", "client_name": "Anna Weber", "client_phone": "+491705556667", "project_type": "SELL", "status": "ACTIVE"})

    ocr_called = {"count": 0}
    orig_scan = docs.scan_document
    orig_dl = owner.download_media

    async def fake_scan(data, mime, doc_kind="vehicle"):
        ocr_called["count"] += 1
        return {"manufacturer": "Porsche", "model": "911", "vin": "WP0ZZZ99ZTS392123"}

    async def fake_dl(media_id):
        return b"dummybytes", "application/pdf"

    docs.scan_document = fake_scan
    owner.download_media = fake_dl
    try:
        # 1. UPLOAD flow: must store WITHOUT calling OCR!
        run(handler.handle_message(text_msg(OWNER, "upload +491705556667", "up1")))
        run(handler.handle_message(text_msg(OWNER, "1", "up2")))  # id_card
        run(handler.handle_message({"id": "up3", "from": OWNER, "type": "document", "document": {"id": "MEDIA_UP", "mime_type": "application/pdf", "filename": "ausweis.pdf"}}))
        assert ocr_called["count"] == 0
        assert len(store._mem_docs) == 1 and store._mem_docs[0]["category"] == "id_card"
        assert "No OCR" in body_of(sent_to(OWNER)[-1])

        # 2. SCAN flow: extracts fields, previews, and saves on confirmation
        run(handler.handle_message(text_msg(OWNER, "scan", "sc1")))
        run(handler.handle_message(text_msg(OWNER, "1", "sc2")))  # Fahrzeugschein
        run(handler.handle_message(text_msg(OWNER, "Anna Weber", "sc3")))
        run(handler.handle_message({"id": "sc4", "from": OWNER, "type": "image", "image": {"id": "MEDIA_SC", "mime_type": "image/jpeg"}}))
        assert ocr_called["count"] == 1
        assert "WP0ZZZ99ZTS392123" in body_of(sent_to(OWNER)[-1])
        run(handler.handle_message(text_msg(OWNER, "1", "sc5")))  # Confirm save
        assert store._mem_leads["l_doc"]["vin"] == "WP0ZZZ99ZTS392123"
        assert store._mem_projects[0]["vin"] == "WP0ZZZ99ZTS392123"
        assert "Template Data" in body_of(sent_to(OWNER)[-1]) or "sell_b2c" in body_of(sent_to(OWNER)[-1])
    finally:
        docs.scan_document = orig_scan
        owner.download_media = orig_dl


def test_customer_document_ocr_during_sell_qualification():
    reset()
    async def fake_ocr(data, mime):
        return {"manufacturer": "BMW", "model": "320i", "vin": "WBA12345678901234", "licence_plate": "IN-AB 123"}

    async def fake_download(media_id):
        return b"x", "image/jpeg"

    orig_ocr, orig_dl = handler.ocr_extract, handler.download_media
    handler.ocr_extract, handler.download_media = fake_ocr, fake_download
    try:
        run(handler.handle_message(text_msg(CUSTOMER, "Ich möchte mein Auto verkaufen", "d1"), "Anna"))
        run(handler.handle_message({"id": "d2", "from": CUSTOMER, "type": "image", "image": {"id": "MEDIA1", "mime_type": "image/jpeg"}}))
        lead = store.find_lead_by_phone(CUSTOMER)
        assert lead["manufacturer"] == "BMW" and lead["vin"] == "WBA12345678901234"
        assert "Zeitraum" in body_of(sent_to(CUSTOMER)[-1])
    finally:
        handler.ocr_extract, handler.download_media = orig_ocr, orig_dl


def test_docs_command_lists_customer_documents():
    reset()
    store._mem_leads["l1"] = {"id": "l1", "name": "Docs Kunde", "phone": "+49170555666", "status": "NEW"}
    store.save_customer_document({
        "lead_id": "l1", "customer_name": "Docs Kunde", "category": "id",
        "filename": "ausweis.jpg", "file_url": "https://example.test/ausweis.jpg",
    })
    run(handler.handle_message(text_msg(OWNER, "docs Docs Kunde", "d1")))
    body = body_of(sent_to(OWNER)[-1])
    assert "ausweis.jpg" in body and "https://example.test/ausweis.jpg" in body
    run(handler.handle_message(text_msg(OWNER, "docs Niemand Unbekannt", "d2")))
    assert "Nothing found" in body_of(sent_to(OWNER)[-1])


def test_slow_handler_answers_twilio_within_budget_then_sends_rest():
    reset()
    wa.OUTBOX.clear()

    async def slow_turn():
        await wa.send_message(OWNER, "first")
        await asyncio.sleep(0.5)
        await wa.send_message(OWNER, "late")

    async def scenario():
        replies = await wa.run_within_twiml_budget(OWNER, slow_turn, budget=0.1)
        assert replies and "first" in replies[0] and all("late" not in r for r in replies)
        await asyncio.sleep(0.8)  # let the detached handler finish

    rest_calls = []

    class _FakeResp:
        def raise_for_status(self): pass
        def json(self): return {"sid": "SMfake"}

    class _FakeClient:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, data=None, auth=None, **k):
            rest_calls.append(data)
            return _FakeResp()

    orig_client = wa.httpx.AsyncClient
    wa.httpx.AsyncClient = _FakeClient
    try:
        run(scenario())
    finally:
        wa.httpx.AsyncClient = orig_client
    # the late reply must not be lost: it goes out through the REST API
    assert any("late" in (c or {}).get("Body", "") for c in rest_calls)


def test_mail_review_queue_approve_and_deny():
    from app.services import email_triage_store as tstore

    reset()
    tstore.reset_memory()
    row = tstore.log_decision({
        "message_id": "<m1@test>",
        "sender_email": "unsure.buyer@gmail.com",
        "sender_name": "Unsure Buyer",
        "reply_to": "unsure.buyer@gmail.com",
        "subject": "BMW Anfrage",
        "body_preview": "Hallo, hätten Sie eine Limousine?",
        "intent": "BUY",
        "decision": "review",
        "category": "lead_buy",
        "layer": "2",
        "score": 4,
        "confidence": 0.65,
        "reason": "AI: borderline inquiry",
    })
    sid = tstore.short_id(row)

    run(handler.handle_message(text_msg(OWNER, "mail", "m_list")))
    assert sid in body_of(sent_to(OWNER)[-1])

    # Reclassify using 1-based index (`mail type 1 seller`) without needing hex ID lookup
    run(handler.handle_message(text_msg(OWNER, "mail type 1 seller", "m_type")))
    assert "Reclassified" in body_of(sent_to(OWNER)[-1]) and "seller" in body_of(sent_to(OWNER)[-1])

    run(handler.handle_message(text_msg(OWNER, f"mail no {sid}", "m_no")))
    assert "Ignored" in body_of(sent_to(OWNER)[-1])
    assert tstore.get_rule("unsure.buyer@gmail.com") == "deny"


def test_whatsapp_reminders_and_done_sync():
    from datetime import datetime, timezone
    from app.services import reminder_service as rs

    reset()
    rs.reset_memory()
    rem = rs.create_reminder(
        title="Erstkontakt fällig: Herr Weber",
        due_at=datetime(2026, 11, 25, 8, 0, tzinfo=timezone.utc),
        customer_name="Herr Weber",
        customer_contact="weber@mail.de",
    )
    sid = rs.short_id(rem)

    run(handler.handle_message(text_msg(OWNER, "reminders", "rem_1")))
    assert sid in body_of(sent_to(OWNER)[-1]) and "Herr Weber" in body_of(sent_to(OWNER)[-1])

    # Mark done using 1-based index `done 1`
    run(handler.handle_message(text_msg(OWNER, "done 1", "rem_2")))
    assert "marked as completed" in body_of(sent_to(OWNER)[-1])
    assert rs.find_reminder(rem["id"])["status"] == "COMPLETED"


# ─── Founder Voice Commands (Local Whisper + Intent Router) ───────────────

def audio_msg(sender, media_id, mid, mime="audio/ogg"):
    return {"id": mid, "from": sender, "type": "audio", "audio": {"id": media_id, "mime_type": mime}}


def test_founder_voice_list_meetings_today_tomorrow_and_empty():
    from app.services import voice_intent_service as vis

    reset()
    now_b = datetime.now(ms.BERLIN_TZ)
    today_d = now_b.date()
    tomorrow_d = today_d + timedelta(days=1)
    after_d = today_d + timedelta(days=2)

    # Seed one meeting today (23:00-23:45 Berlin or 15:00 Berlin) and one tomorrow
    t_today_s = datetime.combine(today_d, time(15, 0), tzinfo=ms.BERLIN_TZ).astimezone(timezone.utc)
    store._mem_meetings.append({
        "id": "m_today",
        "title": "Termin mit Thomas Müller",
        "client_name": "Thomas Müller",
        "vehicle": "BMW M4",
        "status": "SCHEDULED",
        "start_time": t_today_s.isoformat(),
        "end_time": (t_today_s + timedelta(hours=1)).isoformat(),
        "location_type": "OFFLINE_ONSITE",
    })
    t_tom_s = datetime.combine(tomorrow_d, time(11, 0), tzinfo=ms.BERLIN_TZ).astimezone(timezone.utc)
    store._mem_meetings.append({
        "id": "m_tom",
        "title": "Termin mit Anna Weber",
        "client_name": "Anna Weber",
        "vehicle": "Audi RS6",
        "status": "SCHEDULED",
        "start_time": t_tom_s.isoformat(),
        "end_time": (t_tom_s + timedelta(hours=1)).isoformat(),
        "location_type": "ONLINE",
    })

    transcripts = {
        "AUD_TODAY": ("Was sind meine Termine heute?", "de", {"intent": "list_meetings", "date_from": today_d.isoformat(), "date_to": today_d.isoformat(), "confidence": 0.95, "language": "de"}),
        "AUD_TOM": ("What are my meetings tomorrow?", "en", {"intent": "list_meetings", "date_from": tomorrow_d.isoformat(), "date_to": tomorrow_d.isoformat(), "confidence": 0.95, "language": "en"}),
        "AUD_EMPTY": ("Termine übermorgen", "de", {"intent": "list_meetings", "date_from": after_d.isoformat(), "date_to": after_d.isoformat(), "confidence": 0.92, "language": "de"}),
    }

    current_id = {"val": None}
    orig_dl, orig_tr, orig_parse = handler.download_media, handler.transcribe_voice, vis.parse_voice_command

    async def fake_dl(media_id):
        current_id["val"] = media_id
        return b"OggS-audio", "audio/ogg"

    async def fake_tr(data, mime):
        txt, lang, _ = transcripts[current_id["val"]]
        return {"text": txt, "language": lang, "duration": 3.2}

    async def fake_parse(transcript, now_berlin=None, detected_lang=None):
        _, _, payload = transcripts[current_id["val"]]
        return vis.validate_voice_intent(payload, now_b, transcript=transcript, detected_lang=detected_lang)

    handler.download_media, handler.transcribe_voice, vis.parse_voice_command = fake_dl, fake_tr, fake_parse
    try:
        # 1. Today -> includes Thomas Müller, excludes tomorrow's Anna Weber
        run(handler.handle_message(audio_msg(OWNER, "AUD_TODAY", "v_l1")))
        msgs = [body_of(m) for m in sent_to(OWNER)[-2:]]
        assert "Was sind meine Termine heute?" in msgs[0]
        assert "Thomas Müller" in msgs[1] and "Anna Weber" not in msgs[1]

        # 2. Tomorrow -> includes Anna Weber, excludes Thomas Müller
        run(handler.handle_message(audio_msg(OWNER, "AUD_TOM", "v_l2")))
        msgs = [body_of(m) for m in sent_to(OWNER)[-2:]]
        assert "I heard" in msgs[0]
        assert "Anna Weber" in msgs[1] and "Thomas Müller" not in msgs[1]

        # 3. Day after tomorrow -> empty
        run(handler.handle_message(audio_msg(OWNER, "AUD_EMPTY", "v_l3")))
        assert "Keine Termine" in body_of(sent_to(OWNER)[-1])
    finally:
        handler.download_media, handler.transcribe_voice, vis.parse_voice_command = orig_dl, orig_tr, orig_parse


def test_founder_voice_schedule_full_disambig_clash_missing_and_past_date():
    from app.services import voice_intent_service as vis

    reset()
    day = _next_mon_to_sat()
    now_b = datetime.now(ms.BERLIN_TZ)

    # Seed customers: 1 unique ("John Smith" / umlaut "Jürgen Böhm"), 2 duplicate "Müller"
    store._mem_leads["l_john"] = {
        "id": "l_john", "name": "John Smith", "phone": "+491701112233", "email": "john@smith.de",
        "intent": "BUY_INTENT", "target_vehicle": "Porsche Taycan", "status": "QUALIFIED",
    }
    store._mem_leads["l_m1"] = {
        "id": "l_m1", "name": "Thomas Müller", "phone": "+491702221111", "intent": "SELL_INTENT", "target_vehicle": "Audi A6",
    }
    store._mem_leads["l_m2"] = {
        "id": "l_m2", "name": "Stefan Mueller", "phone": "+491702229999", "intent": "BUY_INTENT", "target_vehicle": "BMW X5",
    }

    audio_fixtures = {}
    current_mid = {"val": None}
    orig_dl, orig_tr, orig_parse = handler.download_media, handler.transcribe_voice, vis.parse_voice_command

    async def fake_dl(media_id):
        current_mid["val"] = media_id
        return b"OggS", "audio/ogg"

    async def fake_tr(data, mime):
        fx = audio_fixtures[current_mid["val"]]
        return {"text": fx["text"], "language": fx["lang"], "duration": 4.0}

    async def fake_parse(transcript, now_berlin=None, detected_lang=None):
        fx = audio_fixtures[current_mid["val"]]
        return vis.validate_voice_intent(fx["intent"], now_b, transcript=transcript, detected_lang=detected_lang)

    handler.download_media, handler.transcribe_voice, vis.parse_voice_command = fake_dl, fake_tr, fake_parse
    try:
        # Case A: Single match + date + time + online -> straight to Confirm card -> confirm by voice -> booked & logged in CRM comms!
        audio_fixtures["V_BOOK"] = {
            "text": f"Schedule a meeting with John Smith on {day.isoformat()} at 2 pm, online",
            "lang": "en",
            "intent": {
                "intent": "schedule_meeting",
                "customer_query": "John Smith",
                "date": day.isoformat(),
                "time": "14:00",
                "format": "online",
                "confidence": 0.96,
                "language": "en",
            },
        }
        run(handler.handle_message(audio_msg(OWNER, "V_BOOK", "vb1")))
        confirm_body = body_of(sent_to(OWNER)[-1])
        assert "Confirm Meeting" in confirm_body
        assert "John Smith" in confirm_body and "14:00 - 15:00" in confirm_body and "Online" in confirm_body
        assert len(store._mem_meetings) == 0  # Must NOT book before explicit confirmation!

        # Confirm via spoken voice reply inside wizard ("Yes.")
        audio_fixtures["V_YES"] = {"text": "Yes.", "lang": "en", "intent": {}}
        run(handler.handle_message(audio_msg(OWNER, "V_YES", "vb2")))
        booked_body = body_of(sent_to(OWNER)[-1])
        assert "Meeting Booked" in booked_body and "John Smith" in booked_body
        assert len(store._mem_meetings) == 1
        assert any("Voice command:" in (c.get("body") or "") and c.get("lead_id") == "l_john" for c in store._mem_comms)

        # Case B: Busy slot (14:00 on `day` is now taken!) -> warns & suggests free slots
        audio_fixtures["V_CLASH"] = {
            "text": f"Schedule meeting with John Smith on {day.isoformat()} at 14:00 online",
            "lang": "en",
            "intent": {
                "intent": "schedule_meeting",
                "customer_query": "John Smith",
                "date": day.isoformat(),
                "time": "14:00",
                "format": "online",
                "confidence": 0.95,
                "language": "en",
            },
        }
        run(handler.handle_message(audio_msg(OWNER, "V_CLASH", "vc1")))
        clash_msgs = [body_of(m) for m in sent_to(OWNER)[-2:]]
        assert "already booked" in clash_msgs[0]
        assert "Free slots on" in clash_msgs[1]
        run(handler.handle_message(text_msg(OWNER, "cancel", "vc2")))

        # Case C: Duplicate customer disambiguation ("Müller" matches Thomas Müller & Stefan Mueller)
        # Pre-spoken date/time (11:00) + missing format -> after picking customer 1, asks format, then Confirm!
        audio_fixtures["V_DIS"] = {
            "text": f"Plane einen Termin mit Herrn Müller am {day.isoformat()} um 11 Uhr",
            "lang": "de",
            "intent": {
                "intent": "schedule_meeting",
                "customer_query": "Herrn Müller",
                "date": day.isoformat(),
                "time": "11:00",
                "format": None,
                "confidence": 0.93,
                "language": "de",
            },
        }
        run(handler.handle_message(audio_msg(OWNER, "V_DIS", "vd1")))
        assert "Which customer?" in body_of(sent_to(OWNER)[-1])
        run(handler.handle_message(text_msg(OWNER, "1", "vd2")))  # Pick first Müller -> carries date & 11:00 forward, asks format!
        assert "Meeting format" in body_of(sent_to(OWNER)[-1])
        run(handler.handle_message(text_msg(OWNER, "2", "vd3")))  # Online -> Confirm card
        assert "Confirm Meeting" in body_of(sent_to(OWNER)[-1]) and "11:00 - 12:00" in body_of(sent_to(OWNER)[-1])
        run(handler.handle_message(text_msg(OWNER, "2", "vd4")))  # Cancel on confirm card
        assert "Booking cancelled" in body_of(sent_to(OWNER)[-1])

        # Case D: Missing time -> jumps directly to free-slot picker on spoken date
        audio_fixtures["V_NOTIME"] = {
            "text": f"Termin mit John Smith am {day.isoformat()}",
            "lang": "de",
            "intent": {
                "intent": "schedule_meeting",
                "customer_query": "John Smith",
                "date": day.isoformat(),
                "time": None,
                "format": None,
                "confidence": 0.90,
                "language": "de",
            },
        }
        run(handler.handle_message(audio_msg(OWNER, "V_NOTIME", "vnt1")))
        assert "Free slots on" in body_of(sent_to(OWNER)[-1])
        run(handler.handle_message(text_msg(OWNER, "cancel", "vnt2")))

        # Case E: Past date -> warns past date and offers upcoming working days
        past_d = (now_b.date() - timedelta(days=3)).isoformat()
        audio_fixtures["V_PAST"] = {
            "text": f"Termin mit John Smith am {past_d} um 10 Uhr",
            "lang": "de",
            "intent": {
                "intent": "schedule_meeting",
                "customer_query": "John Smith",
                "date": past_d,
                "time": "10:00",
                "format": "online",
                "confidence": 0.91,
                "language": "de",
            },
        }
        run(handler.handle_message(audio_msg(OWNER, "V_PAST", "vp1")))
        past_msgs = [body_of(m) for m in sent_to(OWNER)[-2:]]
        assert "in the past" in past_msgs[0]
        assert "Select a date" in past_msgs[1]
        run(handler.handle_message(text_msg(OWNER, "cancel", "vp2")))
    finally:
        handler.download_media, handler.transcribe_voice, vis.parse_voice_command = orig_dl, orig_tr, orig_parse


def test_non_owner_voice_never_triggers_voice_actions_and_errors_are_friendly():
    from app.services.whisper_service import VoiceNoteLimitError

    reset()
    tr_called = {"count": 0}
    orig_dl, orig_tr = handler.download_media, handler.transcribe_voice

    async def fake_dl(media_id):
        return b"OggS", "audio/ogg"

    async def fake_tr_count(data, mime):
        tr_called["count"] += 1
        return {"text": "Schedule a meeting with John Smith tomorrow at 2 pm", "language": "en", "duration": 3.0}

    handler.download_media, handler.transcribe_voice = fake_dl, fake_tr_count
    try:
        # 1. Customer voice note must NOT run founder Whisper/intent router or create meetings
        run(handler.handle_message(audio_msg(CUSTOMER, "CUST_AUD", "ca1"), "External Customer"))
        assert tr_called["count"] == 0
        assert len(store._mem_meetings) == 0

        # 2. Duration cap error on owner voice note -> friendly warning
        async def fake_tr_too_long(data, mime):
            raise VoiceNoteLimitError("duration", 118.0, 90.0)

        handler.transcribe_voice = fake_tr_too_long
        run(handler.handle_message(audio_msg(OWNER, "LONG_AUD", "oa_long")))
        assert "too long" in body_of(sent_to(OWNER)[-1])

        # 3. Unexpected Whisper crash -> friendly bilingual fallback message
        async def fake_tr_crash(data, mime):
            raise RuntimeError("corrupt opus stream")

        handler.transcribe_voice = fake_tr_crash
        run(handler.handle_message(audio_msg(OWNER, "BAD_AUD", "oa_err")))
        assert "konnte nicht transkribiert werden" in body_of(sent_to(OWNER)[-1])
    finally:
        handler.download_media, handler.transcribe_voice = orig_dl, orig_tr


def test_new_voice_command_overrides_unfinished_wizard_and_never_matches_online_stopword():
    from app.services import voice_intent_service as vis

    reset()
    day = _next_mon_to_sat()
    now_b = datetime.now(ms.BERLIN_TZ)

    # Seed both immo.mauritz@t-online.de (contains 'online') and Prisha Patel
    store._mem_leads["l_immo"] = {
        "id": "l_immo", "name": "immo.mauritz@t-online.de", "email": "immo.mauritz@t-online.de",
        "intent": "SELL_INTENT", "target_vehicle": "Fiat 500C Riva",
    }
    store._mem_leads["l_prisha"] = {
        "id": "l_prisha", "name": "Prisha Patel", "phone": "919265299636",
        "intent": "BUY_INTENT", "target_vehicle": "Vehicle TBD",
    }

    # 1. Start an unfinished text schedule wizard so owner_schedule session is active
    run(handler.handle_message(text_msg(OWNER, "schedule", "wiz_start")))
    assert store.get_session(OWNER)["mode"] == "owner_schedule"

    # 2. Without finishing or cancelling, send a brand-new full voice command
    orig_dl, orig_tr, orig_parse = handler.download_media, handler.transcribe_voice, vis.parse_voice_command

    async def fake_dl(_):
        return b"OggS", "audio/ogg"

    async def fake_tr(data, mime):
        return {
            "text": f"Schedule a meeting with Prisha Patel on {day.isoformat()} at 3am online.",
            "language": "en",
            "duration": 3.5,
        }

    async def fake_parse(transcript, now_berlin=None, detected_lang=None):
        return vis.validate_voice_intent(
            {
                "intent": "schedule_meeting",
                "customer_query": "Prisha Patel",
                "date": day.isoformat(),
                "time": "03:00",  # Whisper mishearing "3pm" as "3am" -> normalized to 15:00
                "format": "online",
                "confidence": 0.96,
                "language": "en",
            },
            now_b,
            transcript=transcript,
            detected_lang=detected_lang,
        )

    handler.download_media, handler.transcribe_voice, vis.parse_voice_command = fake_dl, fake_tr, fake_parse
    try:
        run(handler.handle_message(audio_msg(OWNER, "V_OVERRIDE", "wiz_override_1")))
        reply_body = body_of(sent_to(OWNER)[-1])
        assert "Confirm Meeting" in reply_body
        assert "Prisha Patel" in reply_body
        assert "immo.mauritz@t-online.de" not in reply_body
        assert "15:00 - 16:00" in reply_body
        assert "Online" in reply_body
    finally:
        handler.download_media, handler.transcribe_voice, vis.parse_voice_command = orig_dl, orig_tr, orig_parse


def test_whatsapp_to_and_fro_messages_and_reset_flow_boundaries_are_saved():
    reset()
    # Flow 1: Advertised vehicle inquiry (1-step HOT)
    run(handler.handle_message(text_msg(OWNER, "Hello, is the advertised BMW M4 vehicle still available?", "tf_1"), "Founder"))
    run(handler.handle_message(text_msg(OWNER, "Viewing Monday afternoon, call after 2pm", "tf_2"), "Founder"))

    # Reset -> writes explicit flow reset boundary
    run(handler.handle_message(text_msg(OWNER, "reset", "tf_reset"), "Founder"))

    # Flow 2: Combined Sell + Source (2-step HOT)
    run(handler.handle_message(text_msg(OWNER, "Hello, I want to sell my car and buy a replacement vehicle", "tf_3"), "Founder"))
    run(handler.handle_message(text_msg(OWNER, "2020 Audi A6 -> Porsche Cayenne", "tf_4"), "Founder"))
    run(handler.handle_message(text_msg(OWNER, "Sell first within 3 weeks, call at 11am", "tf_5"), "Founder"))

    lead = store.find_lead_by_phone(OWNER)
    lead_comms = [c for c in store._mem_comms if c.get("lead_id") == lead["id"]]
    subjects = [c.get("subject") for c in lead_comms]

    assert "WhatsApp Session Reset" in subjects
    assert subjects.count("WhatsApp Qualification Completed") == 2
    assert sum(1 for c in lead_comms if c.get("is_inbound")) == 5
    assert sum(1 for c in lead_comms if c.get("subject") == "Outbound WhatsApp Bot Reply") == 5


# ─── Transport security ───────────────────────────────────────────────────

def test_signature_verification():
    body = b'{"x":1}'
    settings.WHATSAPP_APP_SECRET = "s3cret"
    try:
        good = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
        assert wa.verify_signature(body, good)
        assert not wa.verify_signature(body, "sha256=deadbeef")
        assert not wa.verify_signature(body, None)
    finally:
        settings.WHATSAPP_APP_SECRET = ""


if __name__ == "__main__":
    setup_module()
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print(f"PASS {name}")
    print(f"\n{len(tests)} tests passed")
