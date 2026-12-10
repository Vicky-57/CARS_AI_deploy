"""
app/services/whisper_service.py
────────────────────────────────────────────────────────────────────────
Whisper Audio Transcription Service using local faster-whisper.
Includes thread-safe lazy/startup loading, DE/EN auto-detection, VAD
silence filtering, automotive/CRM domain vocabulary prompt, and size/duration caps.
"""
import logging
import os
import tempfile
import threading
import time
from typing import Dict, Optional

from config import settings

logger = logging.getLogger("whisper_service")

_model = None
_model_lock = threading.Lock()

DOMAIN_INITIAL_PROMPT = (
    "CAR-AGENTS Terminplanung und CRM. "
    "Termine heute, morgen, übermorgen, diese Woche, Montag, Dienstag, Mittwoch, Donnerstag, Freitag, Samstag. "
    "Termin vereinbaren, Besichtigung, Probefahrt, Kaufvertrag, Fahrzeugschein, TÜV, Vor Ort, Online, "
    "Herr, Frau, Müller, Schmidt, Schneider, Fischer, Weber, Wagner, Becker, Hoffmann. "
    "Schedule a meeting, today's meetings, tomorrow, customer, online, onsite."
)


class VoiceNoteLimitError(ValueError):
    """Raised when an incoming voice note exceeds configured size or duration limits."""

    def __init__(self, reason: str, actual: float, limit: float):
        self.reason = reason  # "size" | "duration"
        self.actual = actual
        self.limit = limit
        super().__init__(f"Voice note {reason} limit exceeded ({actual:.1f} > {limit:.1f})")


def get_model():
    """Thread-safe singleton loader for local faster-whisper model."""
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from faster_whisper import WhisperModel

                t0 = time.monotonic()
                logger.info("Loading local Whisper model '%s' (cpu, int8)...", settings.WHISPER_MODEL_SIZE)
                _model = WhisperModel(settings.WHISPER_MODEL_SIZE, device="cpu", compute_type="int8")
                logger.info("Whisper model '%s' loaded in %.2fs.", settings.WHISPER_MODEL_SIZE, time.monotonic() - t0)
    return _model


def preload_model_background() -> None:
    """Warm up the local Whisper model in a daemon thread so port binding is never delayed."""
    if not getattr(settings, "WHISPER_PRELOAD_ON_STARTUP", True):
        return

    def _runner():
        try:
            get_model()
        except Exception as exc:
            logger.warning("Background Whisper preload skipped/failed: %s", exc)

    threading.Thread(target=_runner, name="whisper-preload", daemon=True).start()


def transcribe_file_detailed(
    file_path: str,
    language: Optional[str] = None,
    max_duration_sec: Optional[int] = None,
) -> Dict:
    """
    Transcribe an audio file using local faster-whisper.
    Returns {"text": str, "language": str, "duration": float, "latency_ms": int}.
    Raises VoiceNoteLimitError if audio duration exceeds `max_duration_sec`.
    """
    t0 = time.monotonic()
    model = get_model()
    segments, info = model.transcribe(
        file_path,
        beam_size=5,
        language=language,
        temperature=0.0,
        vad_filter=True,
        initial_prompt=DOMAIN_INITIAL_PROMPT,
    )
    duration = float(getattr(info, "duration", 0.0) or 0.0)
    limit_sec = settings.WHISPER_MAX_DURATION_SEC if max_duration_sec is None else max_duration_sec
    if limit_sec and duration > limit_sec:
        raise VoiceNoteLimitError("duration", duration, float(limit_sec))

    text = " ".join(seg.text for seg in segments).strip()
    detected_lang = (getattr(info, "language", None) or language or "de").lower()
    latency_ms = int((time.monotonic() - t0) * 1000)
    logger.info(
        "Whisper transcribed %.1fs audio in %dms (lang=%s): %s",
        duration,
        latency_ms,
        detected_lang,
        text[:120],
    )
    return {
        "text": text,
        "language": detected_lang,
        "duration": duration,
        "latency_ms": latency_ms,
    }


def transcribe_bytes_detailed(
    audio_bytes: bytes,
    suffix: str = ".ogg",
    language: Optional[str] = None,
    max_duration_sec: Optional[int] = None,
    max_bytes: Optional[int] = None,
) -> Dict:
    """
    Validate byte length, write temporary file, and run local Whisper with auto-language detection.
    Returns {"text": str, "language": str, "duration": float, "latency_ms": int}.
    """
    byte_limit = settings.WHISPER_MAX_BYTES if max_bytes is None else max_bytes
    if byte_limit and len(audio_bytes) > byte_limit:
        raise VoiceNoteLimitError("size", float(len(audio_bytes)), float(byte_limit))

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix or ".ogg") as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name
    try:
        return transcribe_file_detailed(tmp_path, language=language, max_duration_sec=max_duration_sec)
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass


def transcribe_audio(file_path: str, language: Optional[str] = None) -> str:
    """Backwards-compatible plain-string audio file transcription."""
    return transcribe_file_detailed(file_path, language=language, max_duration_sec=0)["text"]


def transcribe_bytes(audio_bytes: bytes, suffix: str = ".mp3") -> str:
    """Backwards-compatible plain-string byte transcription."""
    return transcribe_bytes_detailed(audio_bytes, suffix=suffix)["text"]
