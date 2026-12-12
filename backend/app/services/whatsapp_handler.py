"""
app/services/whatsapp_handler.py
────────────────────────────────────────────────────────────────────────
Brain of the WhatsApp channel. The webhook hands every incoming message here.

  Founder (number in WHATSAPP_OWNER_PHONES)  -> Founder Cockpit (whatsapp_owner.py)
  Anyone else (customer)                    -> lead capture + fixed
        qualification questions (whatsapp_flow.py) + customer doc upload
────────────────────────────────────────────────────────────────────────
"""
import asyncio
import logging
import re
from typing import Dict, List, Optional

from config import settings
from app.services import document_service as docs
from app.services import whatsapp_flow as flow
from app.services import whatsapp_owner as owner
from app.services import whatsapp_store as store
from app.services.whatsapp_owner import format_deals, format_leads, format_summary
from app.services.whatsapp_service import (
    download_media,
    normalize_phone,
    send_message,
    send_whatsapp_message,
)

logger = logging.getLogger("whatsapp_handler")

_MIME_SUFFIX = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "audio/ogg": ".ogg",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/amr": ".amr",
}


# ─── Entry point ──────────────────────────────────────────────────────────

def owner_phones() -> List[str]:
    raw = f"{settings.WHATSAPP_OWNER_PHONES},{settings.BRIEFING_WHATSAPP_RECIPIENT}"
    return list(dict.fromkeys(p for p in (normalize_phone(x) for x in raw.split(",")) if p))


async def handle_webhook_payload(data: Dict) -> None:
    """Process a full Meta webhook payload (may contain several messages)."""
    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            contacts = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
            for msg in value.get("messages", []):
                try:
                    await handle_message(msg, contacts.get(msg.get("from")))
                except Exception:
                    logger.exception("Error handling WhatsApp message")


def _extract_input(msg: Dict) -> Dict:
    """Normalise Meta / Twilio message shapes into one dict."""
    mtype = msg.get("type")
    out = {"type": mtype, "text": None, "reply_id": None, "media_id": None, "mime": None, "filename": None}
    if mtype == "text":
        out["text"] = msg.get("text", {}).get("body", "")
    elif mtype == "interactive":
        inter = msg.get("interactive", {})
        rep = inter.get("button_reply") or inter.get("list_reply") or {}
        out["reply_id"], out["text"] = rep.get("id"), rep.get("title")
    elif mtype == "button":
        out["reply_id"], out["text"] = msg.get("button", {}).get("payload"), msg.get("button", {}).get("text")
    elif mtype in ("image", "document", "audio"):
        media = msg.get(mtype, {})
        out["media_id"], out["mime"] = media.get("id"), media.get("mime_type")
        out["text"] = media.get("caption")
        out["filename"] = media.get("filename")
    return out


async def handle_twilio_payload(form: Dict) -> None:
    """Convert Twilio's form-encoded WhatsApp webhook (incl. Content button taps) into standard msg dict."""
    sid = form.get("MessageSid") or form.get("SmsMessageSid")
    from_raw = form.get("From", "")
    profile_name = form.get("ProfileName") or "WhatsApp Client"
    body = form.get("Body", "")
    num_media = int(form.get("NumMedia", "0") or 0)
    btn_payload = (form.get("ButtonPayload") or form.get("ListId") or "").strip()

    if num_media > 0 and form.get("MediaUrl0"):
        mime = form.get("MediaContentType0", "image/jpeg")
        mtype = "image" if mime.startswith("image/") else "audio" if mime.startswith("audio/") else "document"
        msg = {
            "id": sid,
            "from": from_raw,
            "type": mtype,
            mtype: {"id": form["MediaUrl0"], "mime_type": mime, "caption": body},
        }
    elif btn_payload:
        msg = {
            "id": sid,
            "from": from_raw,
            "type": "interactive",
            "interactive": {"type": "button_reply", "button_reply": {"id": btn_payload, "title": body or btn_payload}},
        }
    else:
        msg = {
            "id": sid,
            "from": from_raw,
            "type": "text",
            "text": {"body": body},
        }
    try:
        await handle_message(msg, profile_name)
    except Exception:
        logger.exception("Error handling Twilio WhatsApp message")
        try:
            await send_message(from_raw, "⚠️ Something went wrong with that request. Please try again or send `reset`.")
        except Exception:
            pass


# ─── Voice transcription helper (kept top-level so tests can monkeypatch) ──

async def transcribe_voice(data: bytes, mime: str) -> Dict:
    from app.services.whisper_service import transcribe_bytes_detailed
    suffix = _MIME_SUFFIX.get((mime or "").split(";")[0].strip().lower(), ".ogg")
    return await asyncio.to_thread(transcribe_bytes_detailed, data, suffix)


async def _transcribe_owner_voice(phone: str, inp: Dict) -> Optional[Dict]:
    """Download & transcribe a founder voice note, sending a clear reply on limit/error."""
    from app.services.whisper_service import VoiceNoteLimitError

    if not inp.get("media_id"):
        await send_message(phone, "🎤 Voice note could not be read. Please try again or type `help`.")
        return None

    media = await download_media(inp["media_id"])
    if not media:
        await send_message(phone, "🎤 Could not download voice note. Please try again or type your command.")
        return None

    data, dl_mime = media
    mime = inp.get("mime") or dl_mime
    try:
        res = await transcribe_voice(data, mime)
    except VoiceNoteLimitError as lim:
        if lim.reason == "duration":
            await send_message(
                phone,
                f"⚠️ Voice note is too long ({int(lim.actual)}s — max {int(lim.limit)}s). "
                "Please send a shorter voice note or type your command.",
            )
        else:
            await send_message(
                phone,
                "⚠️ Voice note file is too large (max 5 MB). Please send a shorter voice note or type your command.",
            )
        return None
    except Exception:
        logger.exception("Voice transcription failed")
        await send_message(
            phone,
            "🎤 Entschuldigung, die Sprachnachricht konnte nicht transkribiert werden. "
            "Bitte erneut sprechen oder kurz tippen.\n"
            "_(Sorry, I couldn't transcribe that voice note — please try again or type your command.)_",
        )
        return None

    transcript = (res.get("text") or "").strip()
    if not transcript:
        await send_message(
            phone,
            "🎤 Ich konnte nichts Hörbares erkennen. Bitte noch einmal sprechen oder `help` tippen.\n"
            "_(I couldn't hear any speech in that voice note. Please try again or type `help`.)_",
        )
        return None
    return {"text": transcript, "language": res.get("language") or "de"}


async def _resolve_audio_text(inp: Dict) -> Optional[str]:
    if inp["type"] == "audio" and inp["media_id"]:
        media = await download_media(inp["media_id"])
        if not media:
            return None
        try:
            data, mime = media
            res = await transcribe_voice(data, inp.get("mime") or mime)
            return res.get("text")
        except Exception:
            logger.exception("Voice transcription failed")
            return None
    return inp.get("text")


async def handle_message(msg: Dict, profile_name: Optional[str] = None) -> None:
    if store.already_processed(msg.get("id")):
        return
    phone = normalize_phone(msg.get("from"))
    inp = _extract_input(msg)

    if phone in owner_phones():
        session = store.get_session(phone)
        mode = (session or {}).get("mode", "qualify")
        in_qualify_flow = session is not None and mode == "qualify" and not session.get("done")
        in_owner_wizard = session is not None and mode.startswith("owner_") and mode != "owner_help"

        # Dedicated Founder Voice Note path
        if inp["type"] == "audio":
            voice_res = await _transcribe_owner_voice(phone, inp)
            if not voice_res:
                return
            transcript = voice_res["text"]
            detected_lang = voice_res["language"]

            # Inside an active multi-step founder wizard:
            # - If it's a short step reply ('Yes', '1', 'Online'), feed it to the active wizard.
            # - If the founder spoke a brand-new voice command ('Schedule a meeting with...'),
            #   auto-clear the abandoned wizard and execute the new voice command cleanly!
            if in_owner_wizard and owner.is_wizard_step_reply(session, transcript):
                heard_lbl = "Verstanden" if detected_lang.startswith("de") else "I heard"
                await send_message(phone, f'🎤 {heard_lbl}: _"{transcript}"_')
                if owner.is_explicit_exit(transcript):
                    store.delete_session(phone)
                    if owner._clean_token(transcript) in ("cancel", "/cancel", "abort", "stop", "abbrechen"):
                        await send_message(phone, "❌ Cancelled.")
                        return
                await owner.handle_owner(phone, inp, transcript)
                return

            if session is not None and mode.startswith("owner_"):
                store.delete_session(phone)
            await owner.handle_owner_voice(phone, transcript, detected_lang=detected_lang)
            return

        text = (inp.get("text") or "").strip()
        btn_id = (inp.get("reply_id") or "").strip()

        # 1. Active founder multi-step wizard (schedule / upload / scan / disambig)
        if in_owner_wizard and not owner.is_explicit_exit(text):
            await owner.handle_owner(phone, inp, text)
            return

        # 2. Active qualification test on founder phone (keep numbers '1','2','3' inside funnel)
        if in_qualify_flow and not owner.is_explicit_exit(text):
            await handle_customer(phone, profile_name or "WhatsApp Client", inp)
            return

        # 3. Starting a new qualification test from founder phone
        if not owner.is_owner_command(text) and not btn_id and (
            flow.detect_intent(text) in ("BUY", "SELL", "SELL_AND_SOURCE", "ADVERTISED_BUYER")
            or text.lower() in ("hi", "hallo", "hello", "test")
        ):
            if mode.startswith("owner_"):
                store.delete_session(phone)
            await handle_customer(phone, profile_name or "WhatsApp Client", inp)
            return

        await owner.handle_owner(phone, inp, text)
    else:
        await handle_customer(phone, profile_name or "WhatsApp Client", inp)


# ─── OCR helper (kept here so tests can monkeypatch handler.ocr_extract) ──

async def ocr_extract(data: bytes, mime: str) -> Dict:
    return await docs.scan_document(data, mime, doc_kind="vehicle")


async def _specs_from_media(inp: Dict) -> Optional[Dict]:
    if not inp["media_id"] or inp["type"] not in ("image", "document"):
        return None
    media = await download_media(inp["media_id"])
    if not media:
        return None
    data, mime = media
    return await ocr_extract(data, inp["mime"] or mime)


def _specs_to_lead_fields(specs: Dict) -> Dict:
    mapping = {
        "manufacturer": "manufacturer",
        "model": "model",
        "vin": "vin",
        "licence_plate": "license_plate",
        "initial_registration": "initial_registration",
        "mileage": "mileage",
        "power_ps": "power_ps",
        "displacement_ccm": "displacement_ccm",
        "tuv_expiry": "tuev_until",
    }
    return {col: str(specs[k]) for k, col in mapping.items() if specs.get(k) is not None}


def _specs_line(specs: Dict) -> str:
    name = " ".join(str(specs[k]) for k in ("manufacturer", "model") if specs.get(k)) or "Vehicle document"
    extras = [f"VIN {specs['vin']}"] if specs.get("vin") else []
    if specs.get("licence_plate"):
        extras.append(str(specs["licence_plate"]))
    return name + (f" ({', '.join(extras)})" if extras else "")


async def notify_owner(text: str) -> None:
    """Push plain-text alert to configured founder numbers (never attaches footer menus)."""
    for p in owner_phones():
        await send_whatsapp_message(p, text)


def _format_bot_reply_for_log(text: str, buttons: Optional[List] = None) -> str:
    """Format an outbound bot reply (including any interactive options) for the CRM chat timeline."""
    if not buttons:
        return text or ""
    lines = []
    for i, btn in enumerate(buttons, 1):
        title = btn[1] if len(btn) > 1 else str(btn[0])
        desc = btn[2] if len(btn) > 2 else ""
        lines.append(f"{i}. {title}" + (f" — {desc}" if desc else ""))
    return f"{text}\n\n" + "\n".join(lines) + f"\n\n(Reply with 1-{len(buttons)})"


def _intent_to_db_col(intent: Optional[str]) -> str:
    up = (intent or "").upper()
    if up in ("SELL", "SELL_AND_SOURCE"):
        return "SELL_INTENT"
    if up in ("BUY", "ADVERTISED_BUYER"):
        return "BUY_INTENT"
    return "UNKNOWN"


# ─── Customer side ────────────────────────────────────────────────────────

async def handle_customer(phone: str, name: str, inp: Dict) -> None:
    from datetime import datetime, timedelta, timezone

    lead = store.find_lead_by_phone(phone)
    had_existing_lead = lead is not None
    state = store.get_session(phone)
    # Ignore any owner_* session if starting/continuing customer flow
    if state is not None and state.get("mode", "qualify") != "qualify":
        state = None

    first_contact = state is None
    if first_contact:
        state = flow.new_state(inp["text"] or "")
        state["mode"] = "qualify"

    if not lead:
        lead = store.create_lead({
            "name": name,
            "phone": phone,
            "channel": "WHATSAPP",
            "intent": _intent_to_db_col(state.get("intent")),
            "status": "NEW",
            "message": inp["text"] or f"[{inp['type']}]",
        })
    lead_id = lead.get("id")
    name = lead.get("name") or name

    t_in = datetime.now(timezone.utc)
    store.save_communication({
        "lead_id": lead_id,
        "channel": "WHATSAPP",
        "sender_name": name,
        "sender_contact": phone,
        "subject": "Inbound WhatsApp Message (New Flow)" if (first_contact and had_existing_lead) else "Inbound WhatsApp Message",
        "body": inp["text"] or f"[{inp['type']}]",
        "is_inbound": True,
        "timestamp": t_in.isoformat(),
    })

    # Customer already qualified: store uploaded documents (no OCR) & notify founder cleanly.
    if state.get("done"):
        await _after_done(phone, name, lead_id, inp, lang=state.get("lang", "de"))
        return

    reply = None
    if inp["type"] in ("image", "document"):
        specs = await _specs_from_media(inp)
        if specs:
            store.update_lead(lead_id, _specs_to_lead_fields(specs))
            applied = flow.apply_vehicle_document(state, specs)
            if applied:
                state, reply = applied
            else:
                reply = {"text": _ack_document(state["lang"], specs), "buttons": None}
            await notify_owner(f"📄 {name} (+{phone}) sent a document: {_specs_line(specs)}")
        else:
            reply = {"text": "Danke! Wir haben Ihre Datei erhalten." if state["lang"] == "de" else "Thanks! We received your file.", "buttons": None}
            await notify_owner(f"📎 {name} (+{phone}) sent a {inp['type']} (could not be read automatically).")
    elif first_contact:
        reply = flow.prompt(state, first_contact=True)
    else:
        state, reply = flow.handle_input(state, inp["reply_id"], inp["text"])

    state.setdefault("mode", "qualify")
    store.save_session(phone, state)
    if reply:
        await send_message(phone, reply["text"], reply.get("buttons"))
        store.save_communication({
            "lead_id": lead_id,
            "channel": "WHATSAPP",
            "sender_name": "CAR-AGENTS Bot",
            "sender_contact": phone,
            "subject": "Outbound WhatsApp Bot Reply",
            "body": _format_bot_reply_for_log(reply["text"], reply.get("buttons")),
            "is_inbound": False,
            "timestamp": (datetime.now(timezone.utc) + timedelta(milliseconds=5)).isoformat(),
        })

    if state.get("done"):
        await _on_qualified(lead_id, name, phone, state)


def _ack_document(lang: str, specs: Dict) -> str:
    line = _specs_line(specs)
    return f"Danke! Dokument erhalten: {line}" if lang == "de" else f"Thanks! Document received: {line}"


async def _on_qualified(lead_id: str, name: str, phone: str, state: Dict) -> None:
    from datetime import datetime, timedelta, timezone
    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.isoformat()
    summ = flow.summary(state)
    lbl = (state.get("label") or "COLD").capitalize()
    reason = flow.label_reason(state)
    qa = flow.qualification_qa(state)
    intent_col = _intent_to_db_col(state.get("intent"))
    store.update_lead(
        lead_id,
        {
            "intent": intent_col,
            "status": "QUALIFIED" if state["label"] in ("HOT", "WARM") else "NEW",
            "notes": f"WhatsApp qualification: {summ}",
        },
        optional={
            "qualification_stage": "qualified",
            "is_qualified": state["label"] in ("HOT", "WARM"),
            "lead_label": state["label"],
            "label": lbl,
            "label_reason": reason,
            "qualification_answers": qa,
            "founder_alerted_at": now_iso,
        },
    )
    store.save_communication({
        "lead_id": lead_id,
        "channel": "WHATSAPP",
        "sender_name": "CAR-AGENTS Qualification",
        "sender_contact": phone,
        "subject": "WhatsApp Qualification Completed",
        "body": summ,
        "is_inbound": False,
        "timestamp": (now_dt + timedelta(milliseconds=10)).isoformat(),
    })
    await notify_owner(f"{summ}\n👤 {name}\n📞 +{phone}")


async def _after_done(phone: str, name: str, lead_id: Optional[str], inp: Dict, lang: str = "de") -> None:
    from datetime import datetime, timedelta, timezone

    def _log_out(body_txt: str) -> None:
        store.save_communication({
            "lead_id": lead_id,
            "channel": "WHATSAPP",
            "sender_name": "CAR-AGENTS Bot",
            "sender_contact": phone,
            "subject": "Outbound WhatsApp Bot Reply",
            "body": body_txt,
            "is_inbound": False,
            "timestamp": (datetime.now(timezone.utc) + timedelta(milliseconds=5)).isoformat(),
        })

    if inp["type"] in ("image", "document") and inp.get("media_id"):
        media = await download_media(inp["media_id"])
        if media:
            data, mime = media
            row = await docs.store_uploaded_document(
                file_bytes=data,
                filename=inp.get("filename"),
                mime_type=inp.get("mime") or mime,
                customer={"name": name, "phone": phone, "lead_id": lead_id},
                category="other",
                source="WHATSAPP_CUSTOMER",
            )
            ack = "Vielen Dank! Wir haben Ihr Dokument sicher gespeichert." if lang == "de" else "Thank you! We safely stored your document."
            await send_message(phone, ack)
            _log_out(ack)
            link_line = f"\n🔗 {row['file_url']}" if row.get("file_url") else ""
            await notify_owner(f"📎 Document uploaded by {name} (+{phone}): {row.get('filename')}{link_line}")
            return
        ack = "Danke! Wir haben Ihre Datei erhalten." if lang == "de" else "Thanks! We received your file."
        await send_message(phone, ack)
        _log_out(ack)
        await notify_owner(f"📎 {name} (+{phone}) sent a {inp['type']}.")
        return

    ack = (
        "Vielen Dank für Ihre Nachricht! Unser Team hat Ihre Nachricht erhalten und meldet sich schnellstmöglich persönlich bei Ihnen."
        if lang == "de"
        else "Thank you for your message! Our team received it and will get back to you personally shortly."
    )
    await send_message(phone, ack)
    _log_out(ack)
    await notify_owner(f"💬 {name} (+{phone}): {inp['text'] or '[' + inp['type'] + ']'}")
