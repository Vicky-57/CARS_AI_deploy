"""
test_voice_intent.py - offline unit tests for founder WhatsApp voice intent parsing
and Whisper size/duration guardrails (no live Claude API or GPU required).
"""
import asyncio
import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

from app.services import claude_service
from app.services import voice_intent_service as vis
from app.services import whisper_service

BERLIN = ZoneInfo("Europe/Berlin")
# Thursday, 2026-12-10 10:00 Europe/Berlin
FIXED_NOW = datetime(2026, 12, 10, 10, 0, tzinfo=BERLIN)


def run(coro):
    return asyncio.run(coro)


# ─── 1. Helper & Validator Unit Tests ─────────────────────────────────────

def test_clean_customer_query_strips_honorifics():
    assert vis.clean_customer_query("Herrn Müller") == "Müller"
    assert vis.clean_customer_query("Herr Dr. Thomas Schmidt.") == "Thomas Schmidt"
    assert vis.clean_customer_query("Frau Anna Weber!") == "Anna Weber"
    assert vis.clean_customer_query("Mr. John Smith") == "John Smith"
    assert vis.clean_customer_query("Mrs. Jane Doe") == "Jane Doe"
    assert vis.clean_customer_query("  ") is None


def test_normalize_business_time_infers_afternoon_hours():
    assert vis.normalize_business_time("15:00") == "15:00"
    assert vis.normalize_business_time("3:00", transcript="Termin am Freitag um 3") == "15:00"
    assert vis.normalize_business_time("2:30", transcript="Schedule at 2:30") == "14:30"
    assert vis.normalize_business_time("2 pm") == "14:00"
    assert vis.normalize_business_time("10:00") == "10:00"
    assert vis.normalize_business_time("9.15") == "09:15"
    assert vis.normalize_business_time("25:00") is None


def test_validate_confidence_threshold_and_past_date_guard():
    # Low confidence -> downgraded to unknown
    low_conf = vis.validate_voice_intent(
        {"intent": "schedule_meeting", "customer_query": "Müller", "date": "2026-12-12", "time": "15:00", "confidence": 0.45},
        FIXED_NOW,
        transcript="murmel murmel",
    )
    assert low_conf["intent"] == "unknown"
    assert low_conf["raw_intent"] == "schedule_meeting"

    # Past date on schedule_meeting -> rejected cleanly, intent preserved so wizard prompts valid dates
    past = vis.validate_voice_intent(
        {"intent": "schedule_meeting", "customer_query": "Herrn Müller", "date": "2026-12-08", "time": "3:00", "confidence": 0.92, "language": "de"},
        FIXED_NOW,
        transcript="Termin mit Herrn Müller am 08.12. um 3 Uhr",
    )
    assert past["intent"] == "schedule_meeting"
    assert past["customer_query"] == "Müller"
    assert past["date"] is None
    assert past["past_date_rejected"] is True
    assert past["rejected_date"] == "2026-12-08"
    assert past["time"] == "15:00"


# ─── 2. 25 DE/EN Phrase Tests via Mocked Claude JSON Schema ───────────────

PHRASE_CASES = [
    # --- LIST MEETINGS (DE & EN) ---
    (
        "Was sind meine Termine heute?",
        {"intent": "list_meetings", "date_from": "2026-12-10", "date_to": "2026-12-10", "confidence": 0.96, "language": "de"},
        {"intent": "list_meetings", "date_from": "2026-12-10", "date_to": "2026-12-10", "language": "de"},
    ),
    (
        "What are today's meetings?",
        {"intent": "list_meetings", "date_from": "2026-12-10", "date_to": "2026-12-10", "confidence": 0.97, "language": "en"},
        {"intent": "list_meetings", "date_from": "2026-12-10", "date_to": "2026-12-10", "language": "en"},
    ),
    (
        "Welche Termine habe ich morgen?",
        {"intent": "list_meetings", "date_from": "2026-12-11", "date_to": "2026-12-11", "confidence": 0.95, "language": "de"},
        {"intent": "list_meetings", "date_from": "2026-12-11", "date_to": "2026-12-11", "language": "de"},
    ),
    (
        "Show me my meetings tomorrow",
        {"intent": "list_meetings", "date_from": "2026-12-11", "date_to": "2026-12-11", "confidence": 0.94, "language": "en"},
        {"intent": "list_meetings", "date_from": "2026-12-11", "date_to": "2026-12-11", "language": "en"},
    ),
    (
        "Termine übermorgen bitte",
        {"intent": "list_meetings", "date_from": "2026-12-12", "date_to": "2026-12-12", "confidence": 0.92, "language": "de"},
        {"intent": "list_meetings", "date_from": "2026-12-12", "date_to": "2026-12-12", "language": "de"},
    ),
    (
        "Was steht diese Woche noch an Terminen an?",
        {"intent": "list_meetings", "date_from": "2026-12-10", "date_to": "2026-12-13", "confidence": 0.91, "language": "de"},
        {"intent": "list_meetings", "date_from": "2026-12-10", "date_to": "2026-12-13", "language": "de"},
    ),
    (
        "Meetings this week",
        {"intent": "list_meetings", "date_from": "2026-12-10", "date_to": "2026-12-13", "confidence": 0.90, "language": "en"},
        {"intent": "list_meetings", "date_from": "2026-12-10", "date_to": "2026-12-13", "language": "en"},
    ),
    (
        "Welche Termine stehen insgesamt an?",
        {"intent": "list_meetings", "date_from": None, "date_to": None, "confidence": 0.89, "language": "de"},
        {"intent": "list_meetings", "date_from": None, "date_to": None, "language": "de"},
    ),
    (
        "Do I have any upcoming appointments?",
        {"intent": "list_meetings", "date_from": None, "date_to": None, "confidence": 0.90, "language": "en"},
        {"intent": "list_meetings", "date_from": None, "date_to": None, "language": "en"},
    ),
    (
        "Termine am Montag",
        {"intent": "list_meetings", "date_from": "2026-12-14", "date_to": "2026-12-14", "confidence": 0.91, "language": "de"},
        {"intent": "list_meetings", "date_from": "2026-12-14", "date_to": "2026-12-14", "language": "de"},
    ),
    # --- SCHEDULE MEETING (DE & EN) ---
    (
        "Plane einen Termin mit Herrn Müller am Freitag um 15 Uhr",
        {"intent": "schedule_meeting", "customer_query": "Herrn Müller", "date": "2026-12-11", "time": "15:00", "format": None, "confidence": 0.96, "language": "de"},
        {"intent": "schedule_meeting", "customer_query": "Müller", "date": "2026-12-11", "time": "15:00", "format": None, "language": "de"},
    ),
    (
        "Schedule a meeting with John Smith on 15 December at 2 pm, online",
        {"intent": "schedule_meeting", "customer_query": "John Smith", "date": "2026-12-15", "time": "14:00", "format": "online", "confidence": 0.97, "language": "en"},
        {"intent": "schedule_meeting", "customer_query": "John Smith", "date": "2026-12-15", "time": "14:00", "format": "online", "language": "en"},
    ),
    (
        "Vereinbare einen Termin mit Frau Anna Weber morgen um 10:30 Uhr vor Ort",
        {"intent": "schedule_meeting", "customer_query": "Frau Anna Weber", "date": "2026-12-11", "time": "10:30", "format": "offline", "confidence": 0.95, "language": "de"},
        {"intent": "schedule_meeting", "customer_query": "Anna Weber", "date": "2026-12-11", "time": "10:30", "format": "offline", "language": "de"},
    ),
    (
        "Book a meeting with Mr. Becker on Saturday at 11:00 onsite",
        {"intent": "schedule_meeting", "customer_query": "Mr. Becker", "date": "2026-12-12", "time": "11:00", "format": "onsite", "confidence": 0.93, "language": "en"},
        {"intent": "schedule_meeting", "customer_query": "Becker", "date": "2026-12-12", "time": "11:00", "format": "offline", "language": "en"},
    ),
    (
        "Mach bitte einen Termin mit Schmidt am Montag um 4",
        {"intent": "schedule_meeting", "customer_query": "Schmidt", "date": "2026-12-14", "time": "4:00", "format": None, "confidence": 0.90, "language": "de"},
        {"intent": "schedule_meeting", "customer_query": "Schmidt", "date": "2026-12-14", "time": "16:00", "format": None, "language": "de"},
    ),
    (
        "Termin mit Lukas Fischer morgen",
        {"intent": "schedule_meeting", "customer_query": "Lukas Fischer", "date": "2026-12-11", "time": None, "format": None, "confidence": 0.86, "language": "de"},
        {"intent": "schedule_meeting", "customer_query": "Lukas Fischer", "date": "2026-12-11", "time": None, "format": None, "language": "de"},
    ),
    (
        "Schedule a call with Sarah Connor",
        {"intent": "schedule_meeting", "customer_query": "Sarah Connor", "date": None, "time": None, "format": "online", "confidence": 0.85, "language": "en"},
        {"intent": "schedule_meeting", "customer_query": "Sarah Connor", "date": None, "time": None, "format": "online", "language": "en"},
    ),
    (
        "Plane einen Termin am Freitag um 14 Uhr im Büro",
        {"intent": "schedule_meeting", "customer_query": None, "date": "2026-12-11", "time": "14:00", "format": "offline", "address": "CAR-AGENTS Office", "confidence": 0.88, "language": "de"},
        {"intent": "schedule_meeting", "customer_query": None, "date": "2026-12-11", "time": "14:00", "format": "offline", "address": "CAR-AGENTS Office", "language": "de"},
    ),
    (
        "Buche Termin mit +491701234567 am 16.12.2026 um 09:30",
        {"intent": "schedule_meeting", "customer_query": "+491701234567", "date": "2026-12-16", "time": "09:30", "format": None, "confidence": 0.94, "language": "de"},
        {"intent": "schedule_meeting", "customer_query": "+491701234567", "date": "2026-12-16", "time": "09:30", "format": None, "language": "de"},
    ),
    (
        "Schedule meeting with max@example.de tomorrow at 3:30 pm",
        {"intent": "schedule_meeting", "customer_query": "max@example.de", "date": "2026-12-11", "time": "15:30", "format": None, "confidence": 0.95, "language": "en"},
        {"intent": "schedule_meeting", "customer_query": "max@example.de", "date": "2026-12-11", "time": "15:30", "format": None, "language": "en"},
    ),
    # --- UNKNOWN / OUT-OF-SCOPE / LOW CONFIDENCE ---
    (
        "Storniere den Termin mit Müller",
        {"intent": "unknown", "confidence": 0.90, "language": "de"},
        {"intent": "unknown", "language": "de"},
    ),
    (
        "Cancel my 3 pm meeting",
        {"intent": "unknown", "confidence": 0.92, "language": "en"},
        {"intent": "unknown", "language": "en"},
    ),
    (
        "Reschedule meeting with Weber to Monday",
        {"intent": "unknown", "confidence": 0.88, "language": "en"},
        {"intent": "unknown", "language": "en"},
    ),
    (
        "Wie wird das Wetter morgen in München?",
        {"intent": "unknown", "confidence": 0.95, "language": "de"},
        {"intent": "unknown", "language": "de"},
    ),
    (
        "Ähm hallo Test eins zwei",
        {"intent": "schedule_meeting", "customer_query": "Test", "confidence": 0.35, "language": "de"},
        {"intent": "unknown", "language": "de"},
    ),
]


@pytest.mark.parametrize("phrase,mock_llm_json,expected", PHRASE_CASES)
def test_parse_voice_command_25_phrases_with_mocked_claude(monkeypatch, phrase, mock_llm_json, expected):
    captured_prompts = []

    async def fake_claude(prompt: str, max_tokens: int = 320, model: str = None) -> str:
        captured_prompts.append(prompt)
        return json.dumps(mock_llm_json)

    monkeypatch.setattr(claude_service, "call_claude", fake_claude)

    res = run(vis.parse_voice_command(phrase, now_berlin=FIXED_NOW))
    assert len(captured_prompts) == 1
    assert "2026-12-10" in captured_prompts[0]  # Berlin date injected into prompt
    for key, val in expected.items():
        assert res[key] == val, f"Mismatch on {key} for '{phrase}': got {res[key]!r}, expected {val!r}"


def test_deterministic_fallback_when_claude_unavailable(monkeypatch):
    async def broken_claude(prompt: str, max_tokens: int = 320, model: str = None) -> str:
        raise RuntimeError("API offline")

    monkeypatch.setattr(claude_service, "call_claude", broken_claude)

    r1 = run(vis.parse_voice_command("What are today's meetings?", now_berlin=FIXED_NOW))
    assert r1["intent"] == "list_meetings"
    assert r1["date_from"] == "2026-12-10" and r1["date_to"] == "2026-12-10"

    r2 = run(vis.parse_voice_command("Plane einen Termin mit Herrn Müller am Freitag um 15 Uhr online", now_berlin=FIXED_NOW))
    assert r2["intent"] == "schedule_meeting"
    assert r2["customer_query"] == "Müller"
    assert r2["date"] == "2026-12-11"
    assert r2["time"] == "15:00"
    assert r2["format"] == "online"

    r3 = run(vis.parse_voice_command("Cancel my meeting tomorrow", now_berlin=FIXED_NOW))
    assert r3["intent"] == "unknown"


# ─── 3. Whisper Size & Duration Guardrail Unit Tests ──────────────────────

def test_whisper_byte_size_cap_raises():
    with pytest.raises(whisper_service.VoiceNoteLimitError) as exc_info:
        whisper_service.transcribe_bytes_detailed(b"x" * 1024, max_bytes=512)
    assert exc_info.value.reason == "size"


def test_whisper_duration_cap_raises_before_decoding_segments(monkeypatch):
    segments_consumed = {"called": False}

    class FakeInfo:
        duration = 125.0
        language = "de"

    def fake_gen():
        segments_consumed["called"] = True
        yield type("Seg", (), {"text": "should never decode"})()

    class FakeModel:
        def transcribe(self, *args, **kwargs):
            return fake_gen(), FakeInfo()

    monkeypatch.setattr(whisper_service, "get_model", lambda: FakeModel())

    with pytest.raises(whisper_service.VoiceNoteLimitError) as exc_info:
        whisper_service.transcribe_bytes_detailed(b"OggS-fake", max_duration_sec=90)
    assert exc_info.value.reason == "duration"
    assert segments_consumed["called"] is False
