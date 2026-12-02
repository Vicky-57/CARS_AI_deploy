-- v3.7 — mail tags + email_date index (Other bucket, full-inbox view)
ALTER TABLE email_triage ADD COLUMN IF NOT EXISTS tag TEXT;
CREATE INDEX IF NOT EXISTS idx_email_triage_email_date ON email_triage(email_date DESC);
CREATE INDEX IF NOT EXISTS idx_email_triage_tag ON email_triage(tag);
