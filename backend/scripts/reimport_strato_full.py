"""
Full Strato INBOX import + re-tag.
  python backend/scripts/reimport_strato_full.py --days 60

- IMAP opened readonly (never changes read/unread flags, never deletes, never sends).
- Imports every mail in the window that is not yet in email_triage (dedupe by Message-ID).
- Does NOT send WhatsApp alerts or reminders (back-fill only).
- Then: re-triages old layer-0/1 'drop' rows with the current rules (no AI), fills tags and
  fills missing email_date values (IMAP Date header, fallback created_at).
"""
import asyncio
import email as email_lib
import imaplib
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from config import settings  # noqa: E402
from database import get_supabase  # noqa: E402
from app.services import email_triage_store as tstore  # noqa: E402
from app.services.email_triage_service import triage, compute_tag  # noqa: E402
from app.services.outlook_service import _decode_header, _extract_body, _parse_email_date  # noqa: E402

DAYS = 60
if "--days" in sys.argv:
    DAYS = int(sys.argv[sys.argv.index("--days") + 1])


def split_addr(raw: str):
    email_addr = raw.split("<")[-1].replace(">", "").strip() if "<" in raw else raw.strip()
    name = raw.split("<")[0].strip().strip('"') if "<" in raw else email_addr
    return email_addr, name or email_addr


async def import_inbox() -> int:
    sb = get_supabase()
    mails = 0
    with imaplib.IMAP4_SSL(settings.IMAP_HOST, int(settings.IMAP_PORT)) as m:
        m.login(settings.IMAP_USER, settings.IMAP_PASSWORD)
        m.select("INBOX", readonly=True)
        since = (datetime.now(timezone.utc) - timedelta(days=DAYS)).strftime("%d-%b-%Y")
        _, ids = m.search(None, f'(SINCE "{since}")')
        id_list = ids[0].split() if ids[0] else []
        print(f"{len(id_list)} mails in INBOX since {since}")

        known = set()
        try:
            rows = sb.table("email_triage").select("message_id").limit(5000).execute().data or []
            known = {r["message_id"] for r in rows if r.get("message_id")}
        except Exception as e:
            print("known-ids read failed:", e)

        todo = []
        for i, mid in enumerate(id_list):
            try:
                _, d = m.fetch(mid, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
                hm = email_lib.message_from_bytes(d[0][1]) if d and isinstance(d[0], tuple) else None
                msgid = _decode_header(hm.get("Message-ID", "")).strip() if hm else ""
                if not msgid or msgid not in known:
                    todo.append((mid, msgid))
            except Exception:
                todo.append((mid, ""))
            if i % 100 == 0:
                print(f"  scanned headers {i}/{len(id_list)}")
        print(f"{len(todo)} new mails to import")

        for n, (mid, msgid) in enumerate(todo, 1):
            try:
                _, d = m.fetch(mid, "(BODY.PEEK[])")
                msg = email_lib.message_from_bytes(d[0][1])
                message_id = msgid or _decode_header(msg.get("Message-ID", "")).strip() or f"<imap-{mid.decode()}@strato>"
                if tstore.seen_message(message_id):
                    continue
                email_date = _parse_email_date(msg) or datetime.now(timezone.utc)
                sender, sname = split_addr(_decode_header(msg.get("From", "")))
                reply_to, _ = split_addr(_decode_header(msg.get("Reply-To", ""))) if msg.get("Reply-To") else (sender, "")
                subject = _decode_header(msg.get("Subject", ""))
                body = _extract_body(msg)
                if sender.lower() == settings.IMAP_USER.lower():
                    continue
                hdr = {k: _decode_header(v) for k, v in msg.items()}
                t = await triage({"sender_email": sender, "sender_name": sname, "subject": subject, "body": body,
                                  "headers": hdr, "in_thread": False, "own_address": settings.IMAP_USER}, use_ai=True)
                cat = t.get("category") or "other"
                tstore.log_decision({
                    "message_id": message_id, "sender_email": sender, "sender_name": sname,
                    "reply_to": reply_to or sender, "subject": subject, "body_preview": body[:1000],
                    "intent": "SELL" if cat in ("seller", "lead_sell") else "BUY",
                    "decision": t["decision"], "category": cat, "tag": t.get("tag"),
                    "layer": str(t.get("layer")), "score": t.get("score"), "confidence": t.get("confidence"),
                    "reason": t.get("reason"), "extracted_params": t.get("extracted_params") or {},
                    "missing_fields": t.get("missing_fields") or [], "draft_subject": t.get("draft_subject"),
                    "draft_reply": t.get("draft_reply"), "draft_status": t.get("draft_status") or "pending",
                    "priority": t.get("priority") or "NORMAL", "priority_reason": t.get("priority_reason"),
                    "payment_deadline": t.get("payment_deadline"), "multi_requests": t.get("multi_requests") or [],
                    "is_qualified": bool(t.get("is_qualified")),
                    "matched_vehicle_title": t.get("matched_vehicle_title"),
                    "buyer_offer_price": t.get("buyer_offer_price"),
                    "viewing_requested_time": t.get("viewing_requested_time"),
                    "reservation_requested": bool(t.get("reservation_requested")),
                    "parent_contact_key": (reply_to or sender).lower().strip(),
                    "email_date": email_date.isoformat(),
                })
                mails += 1
                if n % 25 == 0:
                    print(f"  imported {n}/{len(todo)}")
            except Exception as e:
                print("  skip:", str(e)[:100])
    return mails


async def retag_and_fix_dates():
    sb = get_supabase()
    rows = sb.table("email_triage").select("*").limit(5000).execute().data or []
    fixed_cat = retagged = dated = 0
    for r in rows:
        upd = {}
        # re-run deterministic rules on old flagged rows (no AI, no cost)
        if r.get("decision") == "drop" and str(r.get("layer")) in ("0", "1") and not r.get("resolution"):
            t = await triage({"sender_email": r.get("sender_email"), "sender_name": r.get("sender_name"),
                              "subject": r.get("subject"), "body": r.get("body_preview") or "", "headers": {},
                              "in_thread": False, "own_address": settings.IMAP_USER}, use_ai=False)
            if t["category"] != r.get("category") or t["decision"] != r.get("decision"):
                upd.update({"category": t["category"], "decision": t["decision"], "reason": t.get("reason")})
                if t["category"] == "invoice":
                    upd["payment_deadline"] = t.get("payment_deadline")
                fixed_cat += 1
        cat = upd.get("category", r.get("category"))
        dec = upd.get("decision", r.get("decision"))
        tag = compute_tag(cat, dec, r.get("sender_email"), r.get("subject"))
        if tag != r.get("tag"):
            upd["tag"] = tag
            retagged += 1
        if not r.get("email_date"):
            upd["email_date"] = r.get("created_at")
            dated += 1
        if upd:
            sb.table("email_triage").update(upd).eq("id", r["id"]).execute()
    print(f"re-classified={fixed_cat} tagged={retagged} dates-filled={dated} (of {len(rows)} rows)")


async def main():
    n = await import_inbox()
    print("imported:", n)
    await retag_and_fix_dates()
    rows = get_supabase().table("email_triage").select("tag,decision,email_date").limit(5000).execute().data or []
    print("TOTAL:", len(rows))
    print("BY TAG:", dict(Counter(r.get("tag") for r in rows)))
    print("BY DECISION:", dict(Counter(r.get("decision") for r in rows)))
    ds = sorted(str(r.get("email_date"))[:10] for r in rows if r.get("email_date"))
    print("DATE RANGE:", ds[0], "->", ds[-1])


if __name__ == "__main__":
    asyncio.run(main())
