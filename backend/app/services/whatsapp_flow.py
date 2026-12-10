"""
app/services/whatsapp_flow.py
────────────────────────────────────────────────────────────────────────
CAR-AGENTS Phase 1 — Customer WhatsApp Lead Qualification Flow (§2–§6).

Aligned 1:1 with `CAR-AGENTS_Phase_1_AI_Lead_Qualification_Requirements_EN.pdf`:
  - §2: Supports Seller, Sourcing (BUY), Combined Sell + Source, Advertised
        Vehicle Buyer, and Other inquiries (German & English).
  - §3 Seller: Make/model & year (or Fahrzeugschein OCR photo), desired sale
        timeframe, vehicle location, preferred channel & contact times.
        (Mileage, asking price, VIN captured if voluntarily given — NOT mandatory.)
  - §4 Advertised Buyer: Fast 1-step flexible reply (NO extensive checklist)
        capturing listing ref, availability/viewing/offer/reservation -> HOT.
  - §5 Sourcing: Preferred make/model or type + intended use, desired purchase
        timeframe, location/search region, preferred channel & contact times.
        (Budget is NOT a mandatory question — captured only if volunteered!)
  - §6 Combined Sell + Source: Both vehicles + timing relationship & callback.

Pure logic: no network, no database. Easy to test and easy to edit.
────────────────────────────────────────────────────────────────────────
"""
import re
from typing import Dict, List, Optional, Tuple

STEP_INTENT = "intent"

# §3 Seller steps
STEP_SELL_VEHICLE = "sell_vehicle"        # free text or photo of Fahrzeugschein
STEP_SELL_TIMEFRAME = "sell_timeframe"    # options
STEP_SELL_LOCATION = "sell_location"      # free text

# §5 Sourcing (BUY) steps — NO mandatory budget step!
STEP_BUY_VEHICLE = "buy_vehicle"          # free text (make/model or type + intended use)
STEP_BUY_TIMEFRAME = "buy_timeframe"      # options
STEP_BUY_LOCATION = "buy_location"        # free text

# §4 Advertised Buyer step — fast 1-step flexible capture (NO checklist)
STEP_ADV_DETAILS = "adv_details"          # free text

# §6 Combined Sell + Source steps
STEP_COMB_VEHICLES = "comb_vehicles"      # free text (current vehicle + desired replacement)
STEP_COMB_TIMING = "comb_timing"          # free text (timing dependency + callback availability)

# Shared final contact availability step (§3 & §5)
STEP_CALLBACK = "callback"                # free text (preferred channel & suitable times)
STEP_DONE = "done"

# Backward-compatibility step aliases
STEP_BUY_URGENCY = STEP_BUY_TIMEFRAME
STEP_BUY_TIMELINE = STEP_BUY_TIMEFRAME
STEP_SELL_URGENCY = STEP_SELL_TIMEFRAME

FREE_TEXT_STEPS = {
    STEP_SELL_VEHICLE,
    STEP_SELL_LOCATION,
    STEP_BUY_VEHICLE,
    STEP_BUY_LOCATION,
    STEP_ADV_DETAILS,
    STEP_COMB_VEHICLES,
    STEP_COMB_TIMING,
    STEP_CALLBACK,
}

# (option_id, German title, English title)
OPTIONS: Dict[str, List[Tuple[str, str, str]]] = {
    STEP_INTENT: [
        ("sell", "Fahrzeug verkaufen", "Sell a vehicle"),
        ("buy", "Fahrzeug suchen", "Source / buy a vehicle"),
        ("sell_and_source", "Verkauf & Suche", "Sell & source"),
        ("advertised", "Inseriertes Fahrzeug", "Advertised vehicle"),
        ("other", "Andere Frage", "Other question"),
    ],
    STEP_SELL_TIMEFRAME: [
        ("quick", "Sofort / diese Woche", "Immediately / this week"),
        ("month", "Binnen 1 Monat", "Within 1 month"),
        ("quarter", "1-3 Monate", "1-3 months"),
        ("valuation", "Nur Orientierung", "Just exploring"),
    ],
    STEP_BUY_TIMEFRAME: [
        ("week", "Sofort / diese Woche", "Immediately / this week"),
        ("month", "Binnen 1 Monat", "Within 1 month"),
        ("quarter", "1-3 Monate", "1-3 months"),
        ("looking", "Nur informieren", "Just looking"),
    ],
}

TEXT = {
    "de": {
        "consent": "Mit Ihrer Antwort stimmen Sie zu, dass wir Ihre Angaben speichern, um Sie zu kontaktieren.",
        "welcome": "Hallo! Hier ist CAR-AGENTS. Vielen Dank fuer Ihre Nachricht.",
        STEP_INTENT: "Wie koennen wir Ihnen weiterhelfen?",
        # §3 Seller
        STEP_SELL_VEHICLE: "Welches Fahrzeug moechten Sie verkaufen? (Marke, Modell, Baujahr / Erstzulassung) - oder senden Sie direkt ein Foto des Fahrzeugscheins.",
        STEP_SELL_TIMEFRAME: "In welchem Zeitraum moechten Sie das Fahrzeug verkaufen?",
        STEP_SELL_LOCATION: "Wo befindet sich das Fahrzeug aktuell? (PLZ oder Stadt)",
        # §5 Sourcing (NO mandatory budget question)
        STEP_BUY_VEHICLE: "Welches Fahrzeug oder welchen Fahrzeugtyp suchen Sie, und wofuer moechten Sie es nutzen? (Marke/Modell, Einsatzzweck & wichtige Wuensche)",
        STEP_BUY_TIMEFRAME: "In welchem Zeitraum moechten Sie das Fahrzeug kaufen?",
        STEP_BUY_LOCATION: "In welcher Region bzw. Stadt befinden Sie sich?",
        # §4 Advertised Buyer (flexible 1-step, NO extensive checklist)
        STEP_ADV_DETAILS: "Vielen Dank fuer Ihr Interesse an einem inserierten Fahrzeug! Um welches Fahrzeug geht es genau, und wie koennen wir helfen (Verfuegbarkeit, Besichtigung, Preisangebot oder Rueckruf inkl. passender Uhrzeit)?",
        # §6 Combined Sell + Source
        STEP_COMB_VEHICLES: "Gerne helfen wir bei Verkauf und Neuanschaffung! Welches Fahrzeug moechten Sie verkaufen (Marke, Modell, Baujahr) und welches Fahrzeug suchen Sie als Ersatz?",
        STEP_COMB_TIMING: "Wie haengen Verkauf und Neuanschaffung zeitlich zusammen, und wie/wann erreichen wir Sie am besten fuer ein kurzes persoenliches Gespraech?",
        # Shared callback availability
        STEP_CALLBACK: "Wie und zu welchen Zeiten erreichen wir Sie am besten fuer ein kurzes persoenliches Gespraech? (z. B. Anruf oder WhatsApp, Uhrzeit)",
        "retry": "Bitte waehlen Sie eine der Optionen unten aus.",
        "done_HOT": "Vielen Dank! Wir melden uns sehr zeitnah persoenlich bei Ihnen.",
        "done_WARM": "Vielen Dank! Wir melden uns in Kuerze persoenlich bei Ihnen.",
        "done_COLD": "Vielen Dank fuer Ihr Interesse! Schreiben Sie uns jederzeit, wenn wir helfen koennen.",
    },
    "en": {
        "consent": "By replying you agree that we store your details to contact you.",
        "welcome": "Hello! This is CAR-AGENTS. Thank you for your message.",
        STEP_INTENT: "How can we help you today?",
        # §3 Seller
        STEP_SELL_VEHICLE: "Which vehicle would you like to sell? (Make, model, year / first registration) - or simply send a photo of the registration papers.",
        STEP_SELL_TIMEFRAME: "What is your desired timeframe for selling the vehicle?",
        STEP_SELL_LOCATION: "Where is the vehicle currently located? (Postal code or city)",
        # §5 Sourcing (NO mandatory budget question)
        STEP_BUY_VEHICLE: "Which make/model or vehicle type are you looking for, and what is its intended use / key requirements?",
        STEP_BUY_TIMEFRAME: "What is your desired purchase timeframe?",
        STEP_BUY_LOCATION: "What is your location or preferred search region?",
        # §4 Advertised Buyer (flexible 1-step, NO extensive checklist)
        STEP_ADV_DETAILS: "Thank you for your interest in an advertised vehicle! Which listing are you referring to, and how can we help (availability, viewing time, price offer, or preferred callback time)?",
        # §6 Combined Sell + Source
        STEP_COMB_VEHICLES: "We would be glad to help with both selling and sourcing! Which vehicle are you selling (make, model, year) and what replacement vehicle are you looking for?",
        STEP_COMB_TIMING: "How are the sale and replacement timed together, and what is the best channel & time to reach you personally?",
        # Shared callback availability
        STEP_CALLBACK: "What is your preferred communication channel and suitable time for a quick personal conversation? (e.g., Call or WhatsApp, time window)",
        "retry": "Please choose one of the options below.",
        "done_HOT": "Thank you! We will personally get back to you very soon.",
        "done_WARM": "Thank you! We will get back to you personally shortly.",
        "done_COLD": "Thank you for your interest! Message us any time if we can help.",
    },
}

_EN_HINTS = {
    "the", "i", "want", "buy", "sell", "looking", "car", "my", "you",
    "hello", "hi", "please", "interested", "is", "are", "vehicle", "listing",
}
_BUY_RE = re.compile(
    r"\b(kaufen|kaufe|kauf|suche|suchen|beschaffung|buy|buying|looking for|source|sourcing)\b"
)
_SELL_RE = re.compile(
    r"\b(verkaufen|verkaufe|verkauf|ankauf|abgeben|sell|selling|valuation|bewertung|inzahlung|inzahlungnahme)\b"
)
_ADV_RE = re.compile(
    r"(inserat|inseriert|noch da|noch verfuegbar|noch verfügbar|besichtigung|probefahrt|"
    r"reservier|mobile\.de|autoscout|kleinanzeigen|still available|test drive|viewing|advertised)",
    re.IGNORECASE,
)
_BUDGET_RE = re.compile(
    r"(?:budget|preis|preisvorstellung|bis|ca\.?|max\.?|biete|offer)\s*[:=]?\s*"
    r"(\d{1,3}(?:[.\s]\d{3})*(?:,\d{2})?\s*(?:€|eur|euro|k)\b|(?:€|eur)\s*\d{1,3}(?:[.\s]\d{3})*)",
    re.IGNORECASE,
)


# ─── Helpers ──────────────────────────────────────────────────────────────

def detect_language(text: str) -> str:
    words = set(re.findall(r"[a-zA-Z]+", (text or "").lower()))
    if re.search(r"[äöüß]", (text or "").lower()):
        return "de"
    return "en" if len(words & _EN_HINTS) >= 2 else "de"


def detect_intent(text: str) -> Optional[str]:
    low = (text or "").lower()
    sell = bool(_SELL_RE.search(low))
    buy = bool(_BUY_RE.search(low))
    adv = bool(_ADV_RE.search(low))
    if sell and buy:
        return "SELL_AND_SOURCE"
    if adv and not sell:
        return "ADVERTISED_BUYER"
    if sell and not buy:
        return "SELL"
    if buy and not sell:
        return "BUY"
    return None


def _extract_voluntary_budget(text: str) -> Optional[str]:
    m = _BUDGET_RE.search(text or "")
    return m.group(1).strip() if m else None


def _title(option: Tuple[str, str, str], lang: str) -> str:
    return option[1] if lang == "de" else option[2]


def _buttons(step: str, lang: str):
    return [(o[0], _title(o, lang)) for o in OPTIONS[step]] if step in OPTIONS else None


def _match_option(step: str, reply_id: Optional[str], text: Optional[str], lang: str) -> Optional[str]:
    options = OPTIONS.get(step, [])
    ids = [o[0] for o in options]
    if reply_id and reply_id in ids:
        return reply_id
    t = (text or "").strip().lower()
    if not t:
        return None
    if t.isdigit() and 1 <= int(t) <= len(options):
        return ids[int(t) - 1]
    for o in options:
        if t in (o[1].lower(), o[2].lower(), o[0]):
            return o[0]
    return None


# ─── State machine ────────────────────────────────────────────────────────

def new_state(first_text: str = "") -> Dict:
    intent = detect_intent(first_text)
    answers: Dict = {}
    vol_budget = _extract_voluntary_budget(first_text)
    if vol_budget:
        answers["voluntary_budget"] = vol_budget

    state = {
        "lang": detect_language(first_text),
        "intent": intent,
        "step": STEP_INTENT,
        "answers": answers,
        "done": False,
        "label": None,
        "first_message": (first_text or "")[:500],
    }
    if intent == "SELL":
        state["step"] = STEP_SELL_VEHICLE
    elif intent == "BUY":
        state["step"] = STEP_BUY_VEHICLE
    elif intent == "SELL_AND_SOURCE":
        state["step"] = STEP_COMB_VEHICLES
    elif intent == "ADVERTISED_BUYER":
        state["step"] = STEP_ADV_DETAILS
    return state


def prompt(state: Dict, first_contact: bool = False) -> Dict:
    lang, step = state["lang"], state["step"]
    t = TEXT[lang]
    if step == STEP_DONE:
        return {"text": t["done_" + (state.get("label") or "COLD")], "buttons": None}
    body = t[step]
    if first_contact:
        body = f"{t['welcome']}\n\n{body}\n\n{t['consent']}"
    return {"text": body, "buttons": _buttons(step, lang)}


def _finish(state: Dict) -> Dict:
    state["step"] = STEP_DONE
    state["done"] = True
    state["label"] = score(state)
    return state


def _advance(state: Dict) -> Dict:
    step, a = state["step"], state["answers"]

    if step == STEP_INTENT:
        choice = a.get("intent")
        if choice == "sell":
            state["intent"], state["step"] = "SELL", STEP_SELL_VEHICLE
        elif choice == "buy":
            state["intent"], state["step"] = "BUY", STEP_BUY_VEHICLE
        elif choice == "sell_and_source":
            state["intent"], state["step"] = "SELL_AND_SOURCE", STEP_COMB_VEHICLES
        elif choice == "advertised":
            state["intent"], state["step"] = "ADVERTISED_BUYER", STEP_ADV_DETAILS
        else:
            state["intent"] = "OTHER"
            return _finish(state)

    # §3 Seller flow: Vehicle -> Timeframe -> Location -> Callback
    elif step == STEP_SELL_VEHICLE:
        state["step"] = STEP_SELL_TIMEFRAME
    elif step == STEP_SELL_TIMEFRAME:
        if a.get("sell_timeframe") == "valuation":
            return _finish(state)
        state["step"] = STEP_SELL_LOCATION
    elif step == STEP_SELL_LOCATION:
        state["step"] = STEP_CALLBACK

    # §5 Sourcing flow: Vehicle/Use -> Timeframe -> Location -> Callback (NO mandatory budget!)
    elif step == STEP_BUY_VEHICLE:
        state["step"] = STEP_BUY_TIMEFRAME
    elif step == STEP_BUY_TIMEFRAME:
        if a.get("buy_timeframe") == "looking":
            return _finish(state)
        state["step"] = STEP_BUY_LOCATION
    elif step == STEP_BUY_LOCATION:
        state["step"] = STEP_CALLBACK

    # §4 Advertised Buyer: 1-step flexible capture -> immediate HOT handoff
    elif step == STEP_ADV_DETAILS:
        return _finish(state)

    # §6 Combined Sell + Source: Vehicles -> Timing/Callback -> finish
    elif step == STEP_COMB_VEHICLES:
        state["step"] = STEP_COMB_TIMING
    elif step == STEP_COMB_TIMING:
        return _finish(state)

    elif step == STEP_CALLBACK:
        return _finish(state)

    return state


def handle_input(state: Dict, reply_id: Optional[str] = None, text: Optional[str] = None) -> Tuple[Dict, Dict]:
    """Apply one customer reply. Returns (new_state, next_prompt)."""
    if state.get("done"):
        return state, prompt(state)

    # Capture any voluntarily mentioned budget/price without ever forcing it (§3 & §5)
    vol_budget = _extract_voluntary_budget(text or "")
    if vol_budget and not state["answers"].get("voluntary_budget"):
        state["answers"]["voluntary_budget"] = vol_budget

    step, lang = state["step"], state["lang"]
    if step in FREE_TEXT_STEPS:
        value = (text or "").strip()
        if not value:
            return state, {"text": TEXT[lang][step], "buttons": None}
        key_map = {
            STEP_SELL_VEHICLE: "vehicle",
            STEP_SELL_LOCATION: "location",
            STEP_BUY_VEHICLE: "vehicle",
            STEP_BUY_LOCATION: "location",
            STEP_ADV_DETAILS: "advertised_inquiry",
            STEP_COMB_VEHICLES: "combined_vehicles",
            STEP_COMB_TIMING: "timing_and_callback",
            STEP_CALLBACK: "callback_availability",
        }
        key = key_map.get(step, step)
        state["answers"][key] = None if value == "-" else value[:300]
    else:
        choice = _match_option(step, reply_id, text, lang)
        if not choice:
            return state, {"text": TEXT[lang]["retry"] + "\n\n" + TEXT[lang][step], "buttons": _buttons(step, lang)}
        state["answers"][step if step != STEP_INTENT else "intent"] = choice

    state = _advance(state)
    return state, prompt(state)


def apply_vehicle_document(state: Dict, specs: Dict) -> Optional[Tuple[Dict, Dict]]:
    """A photo of the registration papers answers the 'which vehicle' question (§3 / §6)."""
    if state.get("done") or state.get("step") not in (STEP_SELL_VEHICLE, STEP_COMB_VEHICLES):
        return None
    parts = [specs.get("manufacturer"), specs.get("model")]
    desc = " ".join(str(p) for p in parts if p) or "Fahrzeugschein"
    if specs.get("first_registration"):
        desc += f" (EZ {specs['first_registration']})"
    if specs.get("vin"):
        desc += f" (VIN {specs['vin']})"
    key = "vehicle" if state.get("step") == STEP_SELL_VEHICLE else "combined_vehicles"
    state["answers"][key] = desc
    state = _advance(state)
    return state, prompt(state)


# ─── Scoring table ────────────────────────────────────────────────────────

def score(state: Dict) -> str:
    a, intent = state["answers"], state.get("intent")
    if intent == "ADVERTISED_BUYER":
        return "HOT"  # §4: Direct buyer of advertised vehicle -> immediate callback priority
    if intent == "SELL_AND_SOURCE":
        return "HOT"  # §6: Dual brokerage opportunity
    if intent == "BUY":
        tf = a.get("buy_timeframe")
        if tf == "week":
            return "HOT"
        if tf in ("month", "quarter"):
            return "WARM"
        return "COLD"
    if intent == "SELL":
        tf = a.get("sell_timeframe")
        if tf == "quick":
            return "HOT"
        if tf in ("month", "quarter"):
            return "WARM"
        return "COLD"
    return "COLD"


_LABEL_ICON = {"HOT": "🔥", "WARM": "🟡", "COLD": "❄️"}


def _option_title(step: str, option_id: Optional[str]) -> Optional[str]:
    for o in OPTIONS.get(step, []):
        if o[0] == option_id:
            return o[2]
    return None


def label_reason(state: Dict) -> str:
    """Human-readable reason for the Hot/Warm/Cold label."""
    a, intent = state["answers"], state.get("intent")
    if intent == "ADVERTISED_BUYER":
        return "Direct inquiry on advertised vehicle (§4)"
    if intent == "SELL_AND_SOURCE":
        return "Combined vehicle sale & sourcing inquiry (§6)"
    if intent == "BUY":
        tf = a.get("buy_timeframe")
        if tf == "week":
            return "Immediate vehicle sourcing request (§5)"
        if tf in ("month", "quarter"):
            return f"Vehicle sourcing ({tf})"
        return "Just looking / general inquiry"
    if intent == "SELL":
        tf = a.get("sell_timeframe")
        if tf == "quick":
            return "Immediate vehicle sale request (§3)"
        if tf in ("month", "quarter"):
            return f"Vehicle sale ({tf})"
        return "Exploratory / orientation only"
    return "General inquiry"


def qualification_qa(state: Dict) -> List[Dict[str, str]]:
    """Returns list of { question, answer } dicts for the frontend LeadDetailPanel."""
    a, intent, lang = state["answers"], state.get("intent"), state.get("lang", "de")
    t = TEXT[lang]
    qa: List[Dict[str, str]] = []

    def _opt_title(step: str, opt_id: Optional[str]) -> str:
        for o in OPTIONS.get(step, []):
            if o[0] == opt_id:
                return o[1] if lang == "de" else o[2]
        return str(opt_id or "")

    if "intent" in a:
        qa.append({"question": t[STEP_INTENT], "answer": _opt_title(STEP_INTENT, a["intent"])})

    if intent == "SELL":
        if a.get("vehicle"):
            qa.append({"question": t[STEP_SELL_VEHICLE], "answer": str(a["vehicle"])})
        if "sell_timeframe" in a:
            qa.append({"question": t[STEP_SELL_TIMEFRAME], "answer": _opt_title(STEP_SELL_TIMEFRAME, a["sell_timeframe"])})
        if a.get("location"):
            qa.append({"question": t[STEP_SELL_LOCATION], "answer": str(a["location"])})
        if a.get("callback_availability"):
            qa.append({"question": t[STEP_CALLBACK], "answer": str(a["callback_availability"])})
    elif intent == "BUY":
        if a.get("vehicle"):
            qa.append({"question": t[STEP_BUY_VEHICLE], "answer": str(a["vehicle"])})
        if "buy_timeframe" in a:
            qa.append({"question": t[STEP_BUY_TIMEFRAME], "answer": _opt_title(STEP_BUY_TIMEFRAME, a["buy_timeframe"])})
        if a.get("location"):
            qa.append({"question": t[STEP_BUY_LOCATION], "answer": str(a["location"])})
        if a.get("callback_availability"):
            qa.append({"question": t[STEP_CALLBACK], "answer": str(a["callback_availability"])})
    elif intent == "ADVERTISED_BUYER":
        if a.get("advertised_inquiry"):
            qa.append({"question": t[STEP_ADV_DETAILS], "answer": str(a["advertised_inquiry"])})
    elif intent == "SELL_AND_SOURCE":
        if a.get("combined_vehicles"):
            qa.append({"question": t[STEP_COMB_VEHICLES], "answer": str(a["combined_vehicles"])})
        if a.get("timing_and_callback"):
            qa.append({"question": t[STEP_COMB_TIMING], "answer": str(a["timing_and_callback"])})

    if a.get("voluntary_budget"):
        qa.append({"question": "Voluntary budget / price", "answer": str(a["voluntary_budget"])})

    return qa


def summary(state: Dict) -> str:
    """English one-line summary for the founder (alerts, lead notes)."""
    a, intent = state["answers"], state.get("intent") or "UNKNOWN"
    label = state.get("label") or score(state)
    parts = [f"{_LABEL_ICON[label]} {label}", intent]
    if intent == "BUY":
        if a.get("vehicle"):
            parts.append(f"Vehicle: {a['vehicle']}")
        v = _option_title(STEP_BUY_TIMEFRAME, a.get("buy_timeframe"))
        if v:
            parts.append(v)
        if a.get("location"):
            parts.append(f"Loc: {a['location']}")
        if a.get("callback_availability"):
            parts.append(f"Callback: {a['callback_availability']}")
    elif intent == "SELL":
        if a.get("vehicle"):
            parts.append(f"Vehicle: {a['vehicle']}")
        v = _option_title(STEP_SELL_TIMEFRAME, a.get("sell_timeframe"))
        if v:
            parts.append(v)
        if a.get("location"):
            parts.append(f"Loc: {a['location']}")
        if a.get("callback_availability"):
            parts.append(f"Callback: {a['callback_availability']}")
    elif intent == "ADVERTISED_BUYER":
        if a.get("advertised_inquiry"):
            parts.append(f"Listing: {a['advertised_inquiry']}")
    elif intent == "SELL_AND_SOURCE":
        if a.get("combined_vehicles"):
            parts.append(f"Vehicles: {a['combined_vehicles']}")
        if a.get("timing_and_callback"):
            parts.append(f"Timing: {a['timing_and_callback']}")
    if a.get("voluntary_budget"):
        parts.append(f"Budget/Price: {a['voluntary_budget']}")
    return " | ".join(parts)
