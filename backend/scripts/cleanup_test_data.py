"""
Remove manual-testing records from the LIVE Supabase DB (leads, projects, meetings,
documents, triage rows, sessions, reminders, communications).
Run:  python backend/scripts/cleanup_test_data.py          (dry run)
      python backend/scripts/cleanup_test_data.py --apply  (delete)
Real customer threads (mobile.de / Kleinanzeigen etc.) are NOT matched.
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from database import get_supabase  # noqa: E402

APPLY = "--apply" in sys.argv

NAME_RE = re.compile(
    r"(vikas|purohit|prisha|priti\s*sha|priyaa|pari\s*rai|steven|anay\s*bhai|debug\s*tester|"
    r"test\s*client|riyaa|\[qa-live-test\]|qa-live)", re.I)
TEST_EMAILS = {
    "vikaspurohit105@gmail.com", "prishapatel021@gmail.com", "prisha@gmail.com",
    "prishapatel@gmail.com", "riyaa662@gmail.com", "info@car-agents.de",
}
TEST_PHONE_TAILS = {"8890278916", "9265299636", "1709999999", "1709999998", "1010101010",
                    "7788787788", "3434343434", "89982828", "929828282", "6767345624",
                    "1701234567", "1708887766", "1709998877"}


def tail(p):
    d = re.sub(r"\D", "", str(p or ""))
    return d[-10:] if len(d) >= 8 else d


def is_test(*vals) -> bool:
    for v in vals:
        s = str(v or "")
        if not s or s == "None":
            continue
        if NAME_RE.search(s):
            return True
        if s.strip().lower() in TEST_EMAILS:
            return True
        t = tail(s)
        if t and t in TEST_PHONE_TAILS:
            return True
    return False


sb = get_supabase()


def fetch(table, limit=5000):
    try:
        return sb.table(table).select("*").limit(limit).execute().data or []
    except Exception as e:
        print(f"  ! cannot read {table}: {e}")
        return []


def delete_ids(table, ids):
    if not ids:
        print(f"  {table}: nothing to delete")
        return
    print(f"  {table}: {'DELETING' if APPLY else 'would delete'} {len(ids)}")
    if APPLY:
        for i in range(0, len(ids), 50):
            sb.table(table).delete().in_("id", ids[i:i + 50]).execute()


leads = fetch("leads")
test_leads = [r for r in leads if is_test(r.get("name"), r.get("email"), r.get("phone"))]
test_lead_ids = [r["id"] for r in test_leads]
print("TEST LEADS:", [(r["name"], r.get("phone")) for r in test_leads])

projects = fetch("projects")
test_projects = [r for r in projects if is_test(r.get("client_name"), r.get("client_email"), r.get("client_phone"))
                 or r.get("lead_id") in test_lead_ids]
test_project_ids = [r["id"] for r in test_projects]
print("TEST PROJECTS:", [r["client_name"] for r in test_projects])

meetings = fetch("meetings")
test_meetings = [r for r in meetings if is_test(r.get("client_name"), r.get("client_phone"), r.get("customer_email"))
                 or r.get("lead_id") in test_lead_ids or r.get("project_id") in test_project_ids]
print("TEST MEETINGS:", [(r["client_name"], str(r.get("start_time"))[:10]) for r in test_meetings])

docs = fetch("customer_documents")
test_docs = [r for r in docs if is_test(r.get("customer_name"), r.get("customer_phone"), r.get("customer_email"))
             or r.get("lead_id") in test_lead_ids or r.get("project_id") in test_project_ids]

comms = fetch("communications")
test_comms = [r for r in comms if r.get("lead_id") in test_lead_ids or is_test(r.get("sender_name"), r.get("sender_contact"))]

econv = fetch("email_conversations")
test_econv = [r for r in econv if r.get("lead_id") in test_lead_ids or is_test(r.get("from_email"))]

triage = fetch("email_triage")
test_triage = [r for r in triage if is_test(r.get("sender_name"), r.get("reply_to"))
               or (r.get("sender_email") or "").lower() in TEST_EMAILS
               or r.get("lead_id") in test_lead_ids
               or str(r.get("message_id") or "").startswith("<qa-live-test")
               or str(r.get("message_id") or "").startswith("<audit-")]
print("TEST TRIAGE ROWS:", [(r.get("sender_email"), (r.get("subject") or "")[:30]) for r in test_triage][:30])

rem = fetch("crm_reminders")
test_rem = [r for r in rem if is_test(r.get("customer_name"), r.get("customer_contact"), r.get("title"))]

print("\n== " + ("APPLYING" if APPLY else "DRY RUN") + " ==")
delete_ids("communications", [r["id"] for r in test_comms])
delete_ids("email_conversations", [r["id"] for r in test_econv])
delete_ids("customer_documents", [r["id"] for r in test_docs])
delete_ids("meetings", [r["id"] for r in test_meetings])
delete_ids("crm_reminders", [r["id"] for r in test_rem])
delete_ids("email_triage", [r["id"] for r in test_triage])
for tbl in ("expenses", "labor_entries"):
    rows = fetch(tbl)
    ids = [r["id"] for r in rows if r.get("project_id") in test_project_ids]
    delete_ids(tbl, ids)
delete_ids("projects", test_project_ids)
delete_ids("leads", test_lead_ids)

# WhatsApp sessions / processed-message markers for test phones
try:
    sess = fetch("whatsapp_sessions")
    sp = [r["phone"] for r in sess if tail(r.get("phone")) in TEST_PHONE_TAILS]
    print(f"  whatsapp_sessions: {'DELETING' if APPLY else 'would delete'} {len(sp)}")
    if APPLY and sp:
        sb.table("whatsapp_sessions").delete().in_("phone", sp).execute()
except Exception as e:
    print("  whatsapp_sessions note:", e)

print("\nDone." if APPLY else "\nRe-run with --apply to delete.")
