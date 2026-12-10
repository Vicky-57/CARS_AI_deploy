-- v3.8 — Sender Blocker & Strato IMAP Spam Sync
ALTER TABLE sender_rules ADD COLUMN IF NOT EXISTS sync_to_strato BOOLEAN DEFAULT TRUE;
ALTER TABLE sender_rules ADD COLUMN IF NOT EXISTS notes TEXT;
