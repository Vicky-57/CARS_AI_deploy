"""
app/services/email_triage_store.py
────────────────────────────────────────────────────────────────────────
Persistence for Phase 1 email inquiries/triage decisions, founder sender rules,
and B2B cooperation/service deals.
Tables: email_triage, sender_rules, b2b_deals (docs/db/supabase_v3_5_phase1.sql).
────────────────────────────────────────────────────────────────────────
"""
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

logger = logging.getLogger("email_triage_store")

_mem_triage: List[Dict] = []
_mem_rules: Dict[str, str] = {}
_mem_b2b: List[Dict] = []
_warned = False


def _use_memory() -> bool:
    from app.services import whatsapp_store as ws
    return bool(ws.MEMORY)


def reset_memory() -> None:
    _mem_triage.clear()
    _mem_rules.clear()
    _mem_b2b.clear()


def _sb():
    from database import get_supabase
    return get_supabase()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _warn_once(e: Exception) -> None:
    global _warned
    if not _warned:
        logger.warning(f"email_triage tables warning: {e}")
        _warned = True


# ─── Decisions & Inquiries ────────────────────────────────────────────────

def seen_message(message_id: Optional[str]) -> bool:
    if not message_id:
        return False
    if any(r.get("message_id") == message_id for r in _mem_triage):
        return True
    if _use_memory():
        return False
    try:
        return bool(_sb().table("email_triage").select("id").eq("message_id", message_id).limit(1).execute().data)
    except Exception as e:
        _warn_once(e)
        return False


def seen_messages_set(limit: int = 800) -> set:
    """Batch fetch recent triaged Message-IDs in 1 query instead of N per-message HTTP queries."""
    seen = {r.get("message_id") for r in _mem_triage if r.get("message_id")}
    if _use_memory():
        return seen
    try:
        rows = (
            _sb().table("email_triage")
            .select("message_id")
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
            .data or []
        )
        for r in rows:
            mid = r.get("message_id")
            if mid:
                seen.add(mid)
    except Exception as e:
        _warn_once(e)
    return seen


def log_decision(rec: Dict) -> Dict:
    """Insert or upsert an inquiry decision row; always returns stored row with id."""
    row = {**rec, "id": rec.get("id") or str(uuid.uuid4()), "created_at": rec.get("created_at") or _now()}
    if _use_memory():
        _mem_triage.append(row)
        return row
    payload = {k: v for k, v in rec.items() if v is not None}
    try:
        res = _sb().table("email_triage").insert(payload).execute()
        stored = res.data[0] if res.data else row
        _mem_triage.append({"message_id": stored.get("message_id"), "id": stored.get("id")})
        return stored
    except Exception as e:
        _warn_once(e)
        _mem_triage.append(row)
        return row


def get_inquiry(row_id: str) -> Optional[Dict]:
    if _use_memory():
        return next((r for r in _mem_triage if r.get("id") == row_id or str(r.get("id", "")).startswith(row_id)), None)
    try:
        rows = _sb().table("email_triage").select("*").eq("id", row_id).limit(1).execute().data or []
        return rows[0] if rows else None
    except Exception:
        return None


def find_inquiry(short_or_full_id: str) -> Optional[Dict]:
    sid = (short_or_full_id or "").strip().lower()
    if not sid:
        return None
    if _use_memory():
        for r in reversed(_mem_triage):
            if str(r.get("id", "")).lower().startswith(sid):
                return r
        return None
    try:
        rows = _sb().table("email_triage").select("*").order("created_at", desc=True).limit(100).execute().data or []
        for r in rows:
            if str(r.get("id", "")).lower().startswith(sid):
                return r
    except Exception as e:
        _warn_once(e)
    return None


def update_decision(row_id: str, fields: Dict) -> Optional[Dict]:
    for r in _mem_triage:
        if r.get("id") == row_id:
            r.update(fields)
    if _use_memory():
        return next((r for r in _mem_triage if r.get("id") == row_id), None)
    try:
        res = _sb().table("email_triage").update(fields).eq("id", row_id).execute()
        return res.data[0] if res.data else None
    except Exception as e:
        _warn_once(e)
        return None


def create_linked_sell_and_source(primary_row: Dict) -> Optional[Dict]:
    """
    §6 Combined Vehicle Sale and Sourcing Inquiries:
      - Uses one central customer contact (`parent_contact_key`).
      - Maintains two separate, linked inquiries (Primary: `seller`, Companion: `sourcing`).
      - Highlights timing and financial dependencies (`dependency_notes`).
      - Does NOT automatically transfer subsequent edits from one inquiry to the other.
    """
    if not primary_row or primary_row.get("linked_inquiry_id"):
        return None

    contact_key = (primary_row.get("reply_to") or primary_row.get("sender_email") or "").lower().strip()
    dep_note = (
        primary_row.get("dependency_notes")
        or "§6 Gekoppelte Anfrage: Verkauf Bestandsfahrzeug & Suchauftrag Neufahrzeug (zeitliche/finanzielle Abhängigkeit beachten)."
    )
    from app.services.email_triage_service import build_draft_reply, compute_missing_fields
    params = dict(primary_row.get("extracted_params") or {})
    sourcing_missing = compute_missing_fields("sourcing", params)
    _, sourcing_draft = build_draft_reply("sourcing", primary_row.get("sender_name") or "", primary_row.get("subject") or "", params, sourcing_missing)

    companion = log_decision({
        "message_id": f"{primary_row.get('message_id') or primary_row['id']}#sourcing",
        "sender_email": primary_row.get("sender_email"),
        "sender_name": primary_row.get("sender_name"),
        "reply_to": primary_row.get("reply_to") or primary_row.get("sender_email"),
        "subject": f"[Suchauftrag / Sourcing §6] {primary_row.get('subject') or ''}",
        "body_preview": primary_row.get("body_preview"),
        "intent": "BUY",
        "decision": primary_row.get("decision") or "lead",
        "category": "sourcing",
        "layer": primary_row.get("layer"),
        "score": primary_row.get("score"),
        "confidence": primary_row.get("confidence"),
        "reason": "§6 Verknüpfter Suchauftrag zur Verkaufsanfrage",
        "extracted_params": params,
        "missing_fields": sourcing_missing,
        "draft_subject": primary_row.get("draft_subject"),
        "draft_reply": sourcing_draft,
        "draft_status": "pending",
        "priority": primary_row.get("priority") or "NORMAL",
        "priority_reason": primary_row.get("priority_reason"),
        "is_qualified": False,
        "linked_inquiry_id": primary_row.get("id"),
        "parent_contact_key": contact_key,
        "dependency_notes": dep_note,
        "email_date": primary_row.get("email_date"),
    })

    update_decision(primary_row["id"], {
        "linked_inquiry_id": companion.get("id"),
        "parent_contact_key": contact_key,
        "dependency_notes": dep_note,
    })
    return companion


def list_inquiries(limit: int = 100, days: Optional[int] = None) -> List[Dict]:
    if _use_memory():
        rows = list(reversed(_mem_triage))
        rows.sort(key=lambda r: str(r.get("email_date") or r.get("created_at") or ""), reverse=True)
        return rows[:limit]
    try:
        q = _sb().table("email_triage").select("*").order("email_date", desc=True).limit(limit)
        if days:
            since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
            q = q.gte("email_date", since)
        rows = q.execute().data or []
        rows.sort(key=lambda r: str(r.get("email_date") or r.get("created_at") or ""), reverse=True)
        return rows[:limit]
    except Exception as e:
        _warn_once(e)
        return []


def list_pending(limit: int = 15) -> List[Dict]:
    if _use_memory():
        rows = [
            r for r in _mem_triage
            if (r.get("decision") in ("review", "lead") or r.get("draft_status") == "pending")
            and not r.get("resolution")
        ]
        return rows[-limit:]
    try:
        rows = (
            _sb().table("email_triage")
            .select("*")
            .is_("resolution", "null")
            .in_("decision", ["review", "lead", "b2b", "invoice"])
            .order("created_at", desc=True)
            .limit(max(limit, 30))
            .execute()
            .data or []
        )
        # Prioritize customer leads/inquiries at the top so items 1, 2, 3 are customer leads first
        def _prio_key(r: Dict) -> int:
            cat = (r.get("category") or "").lower()
            if cat in ("seller", "sourcing", "sell_and_source", "advertised_buyer", "marketplace", "lead_buy", "lead_sell", "other"):
                return 0
            if cat.startswith("b2b"):
                return 1
            return 2

        rows.sort(key=_prio_key)
        return rows[:limit]
    except Exception as e:
        _warn_once(e)
        return [r for r in _mem_triage if r.get("decision") == "review" and not r.get("resolution")][-limit:]


def find_pending(short_id_str: str) -> Optional[Dict]:
    sid = (short_id_str or "").strip().lower().lstrip("#")
    if not sid:
        return None
    pending = list_pending(50)
    # Allow 1-based index (e.g. `mail ok 1`, `mail type 1 seller`) directly from the `mail` list
    if sid.isdigit() and len(sid) <= 2:
        idx = int(sid) - 1
        if 0 <= idx < len(pending):
            return pending[idx]
    for r in pending:
        if str(r.get("id", "")).lower().startswith(sid):
            return r
    return find_inquiry(sid)


def short_id(row: Dict) -> str:
    return str(row.get("id", ""))[:6]


# ─── Sender rules ─────────────────────────────────────────────────────────

def _normalize_pattern(pattern: str) -> str:
    p = (pattern or "").lower().strip()
    if p.startswith("@"):
        p = p[1:]
    return p


def get_rule_record(sender_email: str) -> Optional[Dict]:
    """Return full sender_rules row (pattern, rule, sync_to_strato, notes) if matched by email or domain."""
    addr = (sender_email or "").lower().strip()
    dom = addr.split("@")[-1] if "@" in addr else ""
    if not addr:
        return None
    if _use_memory():
        r = _mem_rules.get(addr) or _mem_rules.get(dom)
        if not r:
            return None
        return r if isinstance(r, dict) else {"pattern": addr if addr in _mem_rules else dom, "rule": r, "sync_to_strato": True}
    try:
        candidates = [c for c in (addr, dom) if c]
        rows = _sb().table("sender_rules").select("*").in_("pattern", candidates).execute().data or []
        by_pat = {r["pattern"]: r for r in rows}
        return by_pat.get(addr) or by_pat.get(dom)
    except Exception as e:
        _warn_once(e)
        return None


def get_rule(sender_email: str) -> Optional[str]:
    rec = get_rule_record(sender_email)
    return rec.get("rule") if rec else None


def set_rule(pattern: str, rule: str, sync_to_strato: bool = True, notes: Optional[str] = None) -> Optional[Dict]:
    pattern = _normalize_pattern(pattern)
    if not pattern or rule not in ("allow", "deny"):
        return None
    rec = {
        "pattern": pattern,
        "rule": rule,
        "sync_to_strato": bool(sync_to_strato),
        "notes": notes or None,
        "created_at": _now(),
    }
    _mem_rules[pattern] = rec
    if _use_memory():
        return rec
    try:
        payload = {"pattern": pattern, "rule": rule, "sync_to_strato": bool(sync_to_strato)}
        if notes is not None:
            payload["notes"] = notes
        res = _sb().table("sender_rules").upsert(payload, on_conflict="pattern").execute()
        return res.data[0] if res.data else rec
    except Exception as e:
        _warn_once(e)
        return rec


def list_rules(rule: Optional[str] = "deny", limit: int = 200) -> List[Dict]:
    if _use_memory():
        out = []
        for k, v in _mem_rules.items():
            row = v if isinstance(v, dict) else {"pattern": k, "rule": v, "sync_to_strato": True}
            if not rule or row.get("rule") == rule:
                out.append(row)
        return out[:limit]
    try:
        q = _sb().table("sender_rules").select("*").order("created_at", desc=True).limit(limit)
        if rule:
            q = q.eq("rule", rule)
        return q.execute().data or []
    except Exception as e:
        _warn_once(e)
        return []


def delete_rule(pattern: str) -> bool:
    pat = _normalize_pattern(pattern)
    if not pat:
        return False
    _mem_rules.pop(pat, None)
    if _use_memory():
        return True
    try:
        _sb().table("sender_rules").delete().eq("pattern", pat).execute()
        return True
    except Exception as e:
        _warn_once(e)
        return False


def bulk_mark_sender_spam(pattern: str) -> int:
    """Retroactively mark all existing email_triage rows matching exact email or domain as Suspected Spam."""
    pat = _normalize_pattern(pattern)
    if not pat:
        return 0
    is_email = "@" in pat
    updates = {
        "decision": "drop",
        "category": "spam",
        "tag": "Suspected Spam",
        "draft_status": "none",
        "resolution": "no",
        "resolved_at": _now(),
        "reason": f"Blocked sender rule ({pat})",
    }
    if _use_memory():
        cnt = 0
        for r in _mem_triage:
            se = (r.get("sender_email") or "").lower()
            if (is_email and se == pat) or (not is_email and (se == pat or se.endswith("@" + pat) or se.endswith("." + pat))):
                r.update(updates)
                cnt += 1
        return cnt
    try:
        sb = _sb()
        if is_email:
            res = sb.table("email_triage").update(updates).ilike("sender_email", pat).execute()
            return len(res.data or [])
        res = sb.table("email_triage").update(updates).ilike("sender_email", f"%@{pat}").execute()
        res_sub = sb.table("email_triage").update(updates).ilike("sender_email", f"%.{pat}").execute()
        return len(res.data or []) + len(res_sub.data or [])
    except Exception as e:
        _warn_once(e)
        return 0


# ─── B2B Deals (§7 Dedicated B2B CRM Page) ────────────────────────────────

def list_b2b_deals(limit: int = 100) -> List[Dict]:
    if _use_memory():
        return list(reversed(_mem_b2b))[:limit]
    try:
        return _sb().table("b2b_deals").select("*").order("created_at", desc=True).limit(limit).execute().data or []
    except Exception as e:
        _warn_once(e)
        return []


def create_b2b_deal(payload: Dict) -> Dict:
    row = {**payload, "id": payload.get("id") or str(uuid.uuid4()), "created_at": _now(), "updated_at": _now()}
    if _use_memory():
        _mem_b2b.append(row)
        return row
    clean = {k: v for k, v in payload.items() if v is not None}
    try:
        res = _sb().table("b2b_deals").insert(clean).execute()
        return res.data[0] if res.data else row
    except Exception as e:
        _warn_once(e)
        _mem_b2b.append(row)
        return row


def update_b2b_deal(deal_id: str, fields: Dict) -> Optional[Dict]:
    fields = {**fields, "updated_at": _now()}
    if _use_memory():
        for d in _mem_b2b:
            if d.get("id") == deal_id:
                d.update(fields)
                return d
        return None
    try:
        res = _sb().table("b2b_deals").update(fields).eq("id", deal_id).execute()
        return res.data[0] if res.data else None
    except Exception as e:
        _warn_once(e)
        return None


def delete_b2b_deal(deal_id: str) -> bool:
    if _use_memory():
        _mem_b2b[:] = [d for d in _mem_b2b if d.get("id") != deal_id]
        return True
    try:
        _sb().table("b2b_deals").delete().eq("id", deal_id).execute()
        return True
    except Exception as e:
        _warn_once(e)
        return False


# ─── Stats ────────────────────────────────────────────────────────────────

def stats(days: int = 30) -> Dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    if _use_memory():
        rows = list(_mem_triage)
    else:
        try:
            rows = (
                _sb().table("email_triage")
                .select("decision,category,layer,is_qualified,draft_status,created_at")
                .gte("created_at", since.isoformat())
                .limit(5000)
                .execute()
                .data or []
            )
        except Exception as e:
            _warn_once(e)
            rows = []
    out = {
        "total": len(rows),
        "qualified": sum(1 for r in rows if r.get("is_qualified")),
        "pending_drafts": sum(1 for r in rows if r.get("draft_status") == "pending"),
        "decisions": {},
        "categories": {},
        "layers": {},
        "days": days,
    }
    for r in rows:
        for key, field in (("decisions", "decision"), ("categories", "category"), ("layers", "layer")):
            v = str(r.get(field))
            out[key][v] = out[key].get(v, 0) + 1
    return out
