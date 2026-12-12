"""
app/services/voice_intent_service.py
────────────────────────────────────────────────────────────────────────
Structured intent parser for Founder WhatsApp voice notes.
Maps German / English transcripts into a closed, validated command schema:
  - list_meetings     (optional date_from / date_to in Europe/Berlin)
  - schedule_meeting  (customer_query, date, time, format, address)
  - unknown
Never calls downstream APIs directly.
────────────────────────────────────────────────────────────────────────
"""
import json
import logging
import re
import time
from datetime import date, datetime, timedelta
from typing import Dict, Optional, Tuple
from zoneinfo import ZoneInfo

from config import settings
from app.services import claude_service

logger = logging.getLogger("voice_intent_service")

BERLIN_TZ = ZoneInfo("Europe/Berlin")
CONFIDENCE_THRESHOLD = 0.60
VALID_INTENTS = {"list_meetings", "schedule_meeting", "unknown"}
VOICE_INTENT_MODEL = "claude-haiku-4-5"

_HONORIFIC_RE = re.compile(
    r"^(?:herrn|herr|frau|dr\.?|prof\.?|mr\.?|mrs\.?|ms\.?|kunde|kunden|customer|client)\s+",
    flags=re.IGNORECASE,
)

_WEEKDAY_DE = {
    "montag": 0,
    "dienstag": 1,
    "mittwoch": 2,
    "donnerstag": 3,
    "freitag": 4,
    "samstag": 5,
    "sonnabend": 5,
    "sonntag": 6,
}
_WEEKDAY_EN = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}
_MONTHS = {
    "januar": 1, "january": 1, "jan": 1,
    "februar": 2, "february": 2, "feb": 2,
    "märz": 3, "maerz": 3, "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "mai": 5, "may": 5,
    "juni": 6, "june": 6, "jun": 6,
    "juli": 7, "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "oktober": 10, "october": 10, "oct": 10, "okt": 10,
    "november": 11, "nov": 11,
    "dezember": 12, "december": 12, "dec": 12, "dez": 12,
}


def detect_text_language(text: str, hint: Optional[str] = None) -> str:
    if hint and hint.lower().startswith(("de", "en")):
        return "de" if hint.lower().startswith("de") else "en"
    low = f" {(text or '').lower()} "
    de_markers = (" termine ", " termin ", " heute ", " morgen ", " übermorgen ", " herr ", " herrn ", " frau ", " uhr ", " bitte ", " mit ")
    en_markers = (" meeting ", " meetings ", " schedule ", " book ", " today ", " tomorrow ", " with ", " at ")
    de_hits = sum(1 for m in de_markers if m in low)
    en_hits = sum(1 for m in en_markers if m in low)
    if en_hits > de_hits:
        return "en"
    return "de"


def clean_customer_query(raw: Optional[str]) -> Optional[str]:
    """Strip spoken honorifics (Herr/Herrn/Frau/Mr./Mrs.) and punctuation from a customer query."""
    if not raw:
        return None
    cleaned = str(raw).strip().strip(".,;:!?\"'()[]{}")
    # Repeatedly peel leading honorifics, e.g. "Herrn Dr. Müller" -> "Müller"
    for _ in range(3):
        nxt = _HONORIFIC_RE.sub("", cleaned).strip()
        if nxt == cleaned:
            break
        cleaned = nxt
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,;:!?\"'")
    return cleaned or None


def _parse_iso_date(val: Optional[str]) -> Optional[date]:
    if not val or not isinstance(val, str):
        return None
    s = val.strip()
    if len(s) >= 10:
        s = s[:10]
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def normalize_business_time(raw_time: Optional[str], transcript: str = "") -> Optional[str]:
    """
    Normalize a time string into 24-hour 'HH:MM'.
    Applies business-hours inference (01:00..06:59 -> 13:00..18:59) unless explicit morning marker is present.
    """
    if not raw_time or not isinstance(raw_time, str):
        return None
    s = raw_time.strip().lower()
    t_low = (transcript or "").lower()
    is_pm = bool(
        re.search(r"(?:\b\d{1,2}(?:[:.]\d{2})?\s*(?:pm|p\.m\.)\b|\b(?:nachmittags|abends|in the afternoon)\b)", s)
        or re.search(r"(?:\b\d{1,2}(?:[:.]\d{2})?\s*(?:pm|p\.m\.)\b|\b(?:nachmittags|abends|in the afternoon)\b)", t_low)
    )
    # Only treat 1..6 as literal middle-of-the-night AM if user explicitly said "in the morning"/"morgens"/"nachts";
    # Whisper frequently mishears spoken "3pm" as "3am", and CAR-AGENTS working hours are strictly 09:00-18:00.
    explicit_early_morning = bool(re.search(r"\b(morgens|vormittags|nachts|in the morning|at night)\b", f"{s} {t_low}"))
    is_am = bool(
        re.search(r"\b\d{1,2}(?:[:.]\d{2})?\s*(?:am|a\.m\.)\b", f"{s} {t_low}")
    ) or explicit_early_morning

    m = re.search(r"\b(\d{1,2})(?:[:.](\d{2}))?\b", s)
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2) or 0)
    if minute < 0 or minute > 59 or hour < 0 or hour > 23:
        return None

    if is_pm and 1 <= hour <= 11:
        hour += 12
    elif is_am and hour == 12:
        hour = 0
    elif 1 <= hour <= 6 and not explicit_early_morning:
        # Working hours are 09:00-18:00: spoken "at 3" (or Whisper mishearing "3pm" as "3am") means 15:00
        hour += 12

    return f"{hour:02d}:{minute:02d}"


def normalize_format(raw_fmt: Optional[str]) -> Optional[str]:
    if not raw_fmt or not isinstance(raw_fmt, str):
        return None
    low = raw_fmt.strip().lower()
    if low in ("online", "video", "call", "telefon", "phone", "zoom", "teams"):
        return "online"
    if low in ("offline", "onsite", "vor ort", "vor_ort", "in-person", "in_person", "office", "büro", "buero"):
        return "offline"
    return None


def _build_reference_calendar(today: date, days: int = 14) -> str:
    lines = []
    for offset in range(days):
        d = today + timedelta(days=offset)
        tag = " (TODAY / HEUTE)" if offset == 0 else " (TOMORROW / MORGEN)" if offset == 1 else " (DAY AFTER TOMORROW / ÜBERMORGEN)" if offset == 2 else ""
        lines.append(f"  - {d.strftime('%A')} = {d.isoformat()}{tag}")
    return "\n".join(lines)


def _build_prompt(transcript: str, now_berlin: datetime) -> str:
    today = now_berlin.date()
    cal_block = _build_reference_calendar(today, days=14)
    return f"""You are an intent parser for the founder of CAR-AGENTS (a German automotive brokerage).
Convert the founder's spoken WhatsApp voice transcript (German or English) into strict JSON.

Current Europe/Berlin date & time: {now_berlin.strftime('%A, %Y-%m-%d %H:%M')}
Upcoming calendar reference (use these exact YYYY-MM-DD dates for relative weekdays):
{cal_block}

Supported intents ONLY:
1. "list_meetings": The founder asks to view/check meetings or appointments (e.g. "What are today's meetings?", "Was sind meine Termine heute?", "Termine morgen?", "Meetings this week", "Welche Termine stehen an?").
   - If asking for "today" / "heute": set both date_from and date_to to "{today.isoformat()}".
   - If asking for "tomorrow" / "morgen": set both date_from and date_to to "{(today + timedelta(days=1)).isoformat()}".
   - If asking for a specific day (e.g. "on Friday" / "am Freitag"): set both date_from and date_to to that YYYY-MM-DD.
   - If asking for "this week" / "diese Woche": set date_from to "{today.isoformat()}" and date_to to the upcoming Sunday of this week.
   - If asking generally for upcoming meetings without a specific day/range: set date_from and date_to to null.

2. "schedule_meeting": The founder wants to book/schedule/create a meeting/Termin with a customer/lead.
   - customer_query: customer's name, phone, or email WITHOUT honorifics like "Herr", "Herrn", "Frau", "Mr.", "Mrs." (e.g. "Herrn Müller" -> "Müller"). Null if not mentioned.
   - date: "YYYY-MM-DD" or null if not mentioned.
   - time: 24-hour "HH:MM" or null if not mentioned. Business hours are 09:00-18:00, so spoken "um 3" / "at 3" without AM means "15:00".
   - format: "online" (video/phone/call/online), "offline" (vor Ort/onsite/in-person/im Büro/at office), or null if not explicitly spoken. Do NOT guess format if unspoken.
   - address: explicit address or location if spoken (e.g. "CAR-AGENTS Office" if "im Büro"/"at the office"), else null.

3. "unknown": Anything else (e.g. cancelling, rescheduling, emails, leads, general chatter, unclear audio).

Voice Transcript:
\"\"\"{transcript}\"\"\"

Respond ONLY with a single JSON object (no markdown fences, no commentary):
{{
  "intent": "list_meetings | schedule_meeting | unknown",
  "customer_query": null,
  "date": null,
  "time": null,
  "date_from": null,
  "date_to": null,
  "format": null,
  "address": null,
  "confidence": 0.0,
  "language": "de | en"
}}"""


def validate_voice_intent(
    raw_payload: Dict,
    now_berlin: datetime,
    transcript: str = "",
    detected_lang: Optional[str] = None,
) -> Dict:
    """Validate and sanitize parsed JSON against strict types, confidence threshold, and date rules."""
    today = now_berlin.date()
    lang = raw_payload.get("language")
    if lang not in ("de", "en"):
        lang = detect_text_language(transcript, hint=detected_lang)

    raw_intent = str(raw_payload.get("intent") or "unknown").strip().lower()
    if raw_intent not in VALID_INTENTS:
        raw_intent = "unknown"

    try:
        confidence = float(raw_payload.get("confidence", 0.0) or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    confidence = max(0.0, min(1.0, confidence))

    intent = raw_intent if confidence >= CONFIDENCE_THRESHOLD else "unknown"

    out: Dict = {
        "intent": intent,
        "raw_intent": raw_intent,
        "customer_query": None,
        "date": None,
        "time": None,
        "date_from": None,
        "date_to": None,
        "format": None,
        "address": None,
        "confidence": round(confidence, 3),
        "language": lang,
        "past_date_rejected": False,
        "rejected_date": None,
        "transcript": transcript,
    }

    if intent == "list_meetings":
        d_from = _parse_iso_date(raw_payload.get("date_from")) or _parse_iso_date(raw_payload.get("date"))
        d_to = _parse_iso_date(raw_payload.get("date_to")) or d_from
        if d_from and d_to and d_to < d_from:
            d_from, d_to = d_to, d_from
        out["date_from"] = d_from.isoformat() if d_from else None
        out["date_to"] = d_to.isoformat() if d_to else None
        return out

    if intent == "schedule_meeting":
        out["customer_query"] = clean_customer_query(raw_payload.get("customer_query"))
        sched_date = _parse_iso_date(raw_payload.get("date"))
        if sched_date:
            if sched_date < today:
                out["past_date_rejected"] = True
                out["rejected_date"] = sched_date.isoformat()
                out["date"] = None
            else:
                out["date"] = sched_date.isoformat()
        out["time"] = normalize_business_time(raw_payload.get("time"), transcript=transcript)
        out["format"] = normalize_format(raw_payload.get("format"))
        addr = (raw_payload.get("address") or "").strip() if isinstance(raw_payload.get("address"), str) else ""
        out["address"] = addr or None
        return out

    return out


# ─── Deterministic Offline Fallback (used only when Claude key is absent / unreachable) ──

def _extract_relative_date_fallback(low: str, today: date) -> Optional[Tuple[date, date]]:
    if re.search(r"\b(übermorgen|uebermorgen|day after tomorrow)\b", low):
        d = today + timedelta(days=2)
        return d, d
    if re.search(r"\b(morgen|tomorrow)\b", low):
        d = today + timedelta(days=1)
        return d, d
    if re.search(r"\b(gestern|yesterday)\b", low):
        d = today - timedelta(days=1)
        return d, d
    if re.search(r"\b(diese woche|this week)\b", low):
        days_until_sun = 6 - today.weekday()
        return today, today + timedelta(days=max(0, days_until_sun))
    if re.search(r"\b(heute|today|todays|today's)\b", low):
        return today, today

    # Explicit ISO YYYY-MM-DD
    m_iso = re.search(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b", low)
    if m_iso:
        try:
            d = date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
            return d, d
        except ValueError:
            pass

    # Explicit numeric DD.MM.YYYY or DD.MM.
    m_num = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(\d{2,4})?\b", low)
    if m_num:
        day_n, mon_n = int(m_num.group(1)), int(m_num.group(2))
        yr_raw = m_num.group(3)
        yr_n = (2000 + int(yr_raw)) if yr_raw and len(yr_raw) == 2 else int(yr_raw) if yr_raw else today.year
        try:
            d = date(yr_n, mon_n, day_n)
            if not yr_raw and d < today:
                d = date(today.year + 1, mon_n, day_n)
            return d, d
        except ValueError:
            pass

    # Day + Month name ("15 December", "15. Dezember", "December 15")
    month_pat = "|".join(_MONTHS.keys())
    m_dm = re.search(rf"\b(\d{{1,2}})\.?\s+({month_pat})(?:\s+(20\d{{2}}))?\b", low)
    if not m_dm:
        m_md = re.search(rf"\b({month_pat})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:\s*,?\s*(20\d{{2}}))?\b", low)
        if m_md:
            mon_n = _MONTHS[m_md.group(1)]
            day_n = int(m_md.group(2))
            yr_n = int(m_md.group(3)) if m_md.group(3) else today.year
            try:
                d = date(yr_n, mon_n, day_n)
                return d, d
            except ValueError:
                pass
    else:
        day_n = int(m_dm.group(1))
        mon_n = _MONTHS[m_dm.group(2)]
        yr_n = int(m_dm.group(3)) if m_dm.group(3) else today.year
        try:
            d = date(yr_n, mon_n, day_n)
            return d, d
        except ValueError:
            pass

    # Weekday name
    for wd_name, wd_idx in {**_WEEKDAY_DE, **_WEEKDAY_EN}.items():
        if re.search(rf"\b{wd_name}\b", low):
            delta = (wd_idx - today.weekday()) % 7
            if delta == 0 and re.search(rf"\b(next|nächsten|naechsten|kommenden)\s+{wd_name}\b", low):
                delta = 7
            d = today + timedelta(days=delta)
            return d, d
    return None


def _fallback_parse(transcript: str, now_berlin: datetime, detected_lang: Optional[str] = None) -> Dict:
    """Rule-based fallback when ANTHROPIC_API_KEY is missing or API call fails."""
    text = (transcript or "").strip()
    low = text.lower()
    lang = detect_text_language(text, hint=detected_lang)
    today = now_berlin.date()

    # Guard out-of-scope cancel/reschedule commands so they never misfire as list/schedule
    if re.search(r"\b(cancel|stornier|absag|reschedule|verschieb)\b", low):
        return {"intent": "unknown", "confidence": 0.3, "language": lang}

    is_sched = bool(
        re.search(
            r"\b(schedule|book|arrange|set up|vereinbar|plane|planen|buche|buchen|mach(?:e)?\s+einen\s+termin|termin\s+mit|meeting\s+with)\b",
            low,
        )
    )
    is_list = bool(
        re.search(
            r"\b(what are|what is|show|list|check|do i have|was sind|welche|zeig|hab ich|habe ich|was steht)\b.*\b(meetings?|appointments?|termine?)\b"
            r"|\b(today'?s|todays|tomorrow'?s|tomorrows|heutige[n]?|morgige[n]?)\s+(meetings?|appointments?|termine?)\b"
            r"|\b(meetings?|termine)\s+(heute|morgen|übermorgen|today|tomorrow|this week|diese woche)\b"
            r"|^(meetings?|meine termine|termine|today'?s meetings?)\??$",
            low,
        )
    )

    rel_dates = _extract_relative_date_fallback(low, today)

    if is_sched:
        cust = None
        m_cust = re.search(
            r"\b(?:mit|with|für|for)\s+([A-Za-zÄÖÜäöüß.\-]+(?:\s+[A-Za-zÄÖÜäöüß.\-]+){0,2}?)"
            r"(?=\s+(?:am|on|um|at|morgen|heute|übermorgen|tomorrow|today|next|nächsten|diesen|online|offline|vor\s+ort)\b|[,.?!]|$)",
            text,
            flags=re.IGNORECASE,
        )
        if m_cust:
            cust = clean_customer_query(m_cust.group(1))

        t_str = None
        m_time = re.search(
            r"(?:\b(?:um|at)\s*(\d{1,2})(?:[:.](\d{2}))?\s*(?:uhr|am|pm|a\.m\.|p\.m\.)?\b|\b(\d{1,2})(?:[:.](\d{2}))?\s*(?:uhr|am|pm)\b)",
            low,
        )
        if m_time:
            hh = m_time.group(1) or m_time.group(3)
            mm = m_time.group(2) or m_time.group(4) or "00"
            t_str = f"{hh}:{mm}"

        fmt = None
        if re.search(r"\b(online|video|zoom|teams|telefon|phone call)\b", low):
            fmt = "online"
        elif re.search(r"\b(offline|vor ort|onsite|in person|im büro|at the office)\b", low):
            fmt = "offline"

        addr = "CAR-AGENTS Office" if re.search(r"\b(im büro|ins büro|at the office|in office)\b", low) else None

        return {
            "intent": "schedule_meeting",
            "customer_query": cust,
            "date": rel_dates[0].isoformat() if rel_dates else None,
            "time": t_str,
            "format": fmt,
            "address": addr,
            "confidence": 0.82,
            "language": lang,
        }

    if is_list:
        return {
            "intent": "list_meetings",
            "date_from": rel_dates[0].isoformat() if rel_dates else None,
            "date_to": rel_dates[1].isoformat() if rel_dates else None,
            "confidence": 0.85,
            "language": lang,
        }

    return {"intent": "unknown", "confidence": 0.2, "language": lang}


async def parse_voice_command(
    transcript: str,
    now_berlin: Optional[datetime] = None,
    detected_lang: Optional[str] = None,
) -> Dict:
    """
    Parse a spoken founder transcript into a validated voice intent dict.
    Uses Claude (`claude_service.call_claude`) with Europe/Berlin date context,
    falling back safely if ANTHROPIC_API_KEY is unconfigured or unreachable.
    """
    t0 = time.monotonic()
    clean_txt = (transcript or "").strip()
    now_local = (now_berlin or datetime.now(BERLIN_TZ)).astimezone(BERLIN_TZ)

    if not clean_txt:
        return validate_voice_intent({"intent": "unknown", "confidence": 0.0}, now_local, "", detected_lang)

    raw_payload: Optional[Dict] = None
    is_mocked_claude = getattr(claude_service.call_claude, "__module__", "") != "app.services.claude_service"

    if settings.ANTHROPIC_API_KEY or is_mocked_claude:
        try:
            prompt = _build_prompt(clean_txt, now_local)
            llm_raw = await claude_service.call_claude(prompt, max_tokens=320, model=VOICE_INTENT_MODEL)
            parsed = claude_service._parse_json(llm_raw)
            if parsed and "intent" in parsed:
                raw_payload = parsed
            else:
                logger.warning("Claude voice intent response lacked valid JSON: %s", (llm_raw or "")[:160])
        except Exception as exc:
            logger.warning("Claude voice intent call failed, using deterministic fallback: %s", exc)

    if raw_payload is None:
        raw_payload = _fallback_parse(clean_txt, now_local, detected_lang=detected_lang)

    validated = validate_voice_intent(raw_payload, now_local, transcript=clean_txt, detected_lang=detected_lang)
    latency_ms = int((time.monotonic() - t0) * 1000)
    validated["latency_ms"] = latency_ms
    logger.info(
        "Voice intent parsed in %dms: intent=%s (raw=%s, conf=%.2f, lang=%s, cust=%s, date=%s, time=%s, range=%s..%s)",
        latency_ms,
        validated["intent"],
        validated["raw_intent"],
        validated["confidence"],
        validated["language"],
        validated["customer_query"],
        validated["date"],
        validated["time"],
        validated["date_from"],
        validated["date_to"],
    )
    return validated
