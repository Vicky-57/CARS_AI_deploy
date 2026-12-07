# CAR-AGENTS AI Operations Platform — End-to-End Handover, Tech Stack, WhatsApp Options & Final Deployment Guide

> **Audience:** Client (CAR-AGENTS / Maximilian Lorenz) & Project Management / Engineering Team  
> **Document Version:** `v1.0 (Phase 1 Production Handover)`  
> **Date:** December 2026  
> **Status:** Phase 1 Feature-Complete · Live QA Verified (`64/64` Live Backend Tests + `34/34` Unit Tests = **98/98 Passed**)

---

## 1. Executive Summary

The **CAR-AGENTS AI Operations Platform** automates inbound customer inquiry triage, CRM lead & brokerage deal management, clash-free appointment scheduling, German contract PDF generation with OCR, B2B partner tracking, and Bavarian working-hour follow-up reminders across **Strato Email**, **WhatsApp**, **Google Workspace (Drive & Calendar)**, and a dedicated **Web CRM Portal**.

### Core Phase 1 Operating Principles
- **Human-in-the-Loop Safety (§1–§2):** `EMAIL_AUTO_REPLY=False` by default. The AI classifies inquiries, extracts vehicle/customer parameters, identifies missing details, and prepares German/English reply drafts—**never** sending unapproved messages to customers or deleting emails.
- **Zero Lost Emails:** All Strato inbox emails (both read and unread) are synced read-only (`BODY.PEEK[]`), tagged (`Customer Lead`, `Invoice`, `Bank & Finance`, `B2B`, `Marketplace Notice`, `Rental & Vehicle`, `Newsletter`, `System`, `Suspected Spam`), and retained in full—important bank or invoice documents are never hidden or deleted.
- **Scope Boundary:** Per client direction, all voice / post-call voice-note features (§8/§9 voice) are intentionally excluded.

### Live Staging / Production URLs

| Component | Live URL | Platform |
| :--- | :--- | :--- |
| **Web CRM Portal (Frontend)** | `https://car-agents-omega.vercel.app` | Vercel (Auto-deploy from `main`) |
| **Operations API (Backend)** | `https://car-agents-backend.onrender.com` | Render (Auto-deploy from `main`) |
| **API Interactive Docs** | `https://car-agents-backend.onrender.com/docs` | FastAPI Swagger UI |
| **Database & File Storage** | `https://wvzulyxzuntjnzdykstt.supabase.co` | Supabase PostgreSQL (`v3.7` schema) |
| **Primary Git Repository** | `https://github.com/mckhtech/car-agents` | GitHub (`main` branch) |

---

## 2. End-to-End System Architecture

```mermaid
flowchart LR
    subgraph Channels["Inbound & Outbound Channels"]
        STRATO["Strato Mail (info@car-agents.de)\nIMAP Read-Only + SMTP"]
        WA["WhatsApp Business\n(Twilio / Meta Cloud / Superchat)"]
        WEB["Web CRM Portal\n(React + Vite on Vercel)"]
    end

    subgraph Backend["FastAPI Operations Backend (Render)"]
        TRIAGE["4-Layer AI Email Triage\n(Rules + Claude Haiku 4.5)"]
        WA_ENG["WhatsApp Engine\n(Provider Adapter + Owner 1-14 + Funnel)"]
        CRM["CRM, B2B & Profit Engine"]
        REM["Reminder Engine\n(Bavaria BY Holidays + Working Hours)"]
        MEET["Meeting & Clash Guard\n(30-Min Travel Buffer)"]
        DOCS["OCR (17-Char VIN) &\n4x PyMuPDF Contract Generator"]
        SCHED["APScheduler Cron\n(5-Min Poll + 09:00 Digest)"]
    end

    subgraph Data["Data & Workspace Services"]
        SB[("Supabase PostgreSQL\n+ Storage Bucket")]
        GDRIVE["Google Drive\n(3-Tier Customer Folders)"]
        GCAL["Google Calendar\n(Bi-directional Sync)"]
    end

    STRATO <--> TRIAGE
    WA <--> WA_ENG
    WEB <--> CRM
    WEB <--> TRIAGE
    WEB <--> MEET
    WEB <--> DOCS

    TRIAGE --> SB
    WA_ENG --> SB
    CRM --> SB
    REM --> SB
    REM --> WA_ENG
    MEET --> SB
    MEET <--> GCAL
    DOCS --> SB
    DOCS --> GDRIVE
    SCHED --> TRIAGE
    SCHED --> REM
```

---

## 3. Complete Technology Stack

### 3.1 Frontend (Web CRM Portal)
| Technology | Version / Role | Purpose |
| :--- | :--- | :--- |
| **React** | `18.2.0` | Single-Page Application (SPA) UI framework |
| **Vite** | `5.1.6` | Fast production bundler & dev server |
| **React Router DOM** | `6.23.0` | Client-side routing (`/today`, `/communications`, `/b2b`, `/leads`, `/deals`, `/calendar`, `/contracts`, `/profile`) |
| **Supabase JS SDK** | `2.112.0` | Direct read/write queries & real-time data access |
| **Lucide React & date-fns** | `0.344.0` / `3.6.0` | Modern icon set & Europe/Berlin date formatting |
| **Vercel** | Managed Edge CDN | Automatic HTTPS, global CDN, and Git-triggered builds |

### 3.2 Backend (API, Automation & AI Services)
| Technology | Version / Role | Purpose |
| :--- | :--- | :--- |
| **Python / FastAPI** | `FastAPI >= 0.115.0` | High-performance async REST API & webhook server |
| **Uvicorn + Gunicorn** | `0.31.0` / `22.0.0` | Production ASGI web server |
| **Anthropic Claude API** | `claude-haiku-4-5` & `claude-sonnet` | Layer 2 email classification, parameter extraction, draft replies & document OCR vision |
| **PyMuPDF (`fitz`) + fpdf2** | `1.24.0` / `2.7.9` | Pixel-accurate German PDF contract form-filling (4 legal templates) |
| **APScheduler** | `3.10.4` | Background scheduler (5-min Strato IMAP + due reminder check, 07:00 briefing, 09:00 overdue digest, 12:00 inactivity check) |
| **Python `imaplib` / `smtplib`** | Standard Library (SSL/TLS) | Read-only Strato IMAP (`imap.strato.de:993`) for Inbox/Sent/Drafts + SMTP (`smtp.strato.de:465`) |
| **httpx** | `>= 0.27.0` | Async HTTP client for WhatsApp APIs, Google APIs & webhooks |
| **JWT (`python-jose`) + `bcrypt`** | `3.3.0` / `4.0.1` | Portal authentication & token verification |

### 3.3 Database, Storage & External Integrations
| Service | Purpose |
| :--- | :--- |
| **Supabase PostgreSQL (`v3.7`)** | Central database (`leads`, `projects`, `meetings`, `communications`, `email_triage`, `sender_rules`, `b2b_deals`, `crm_reminders`, `crm_working_hours`, `customer_documents`, `whatsapp_sessions`, `google_auth`) |
| **Supabase Storage** | Fallback cloud document storage (`customer-documents` bucket) when Google OAuth is disconnected |
| **Google OAuth 2.0 (Drive + Calendar)** | 3-tier customer Drive folders (`1. OCR`, `2. Legal Docs`, `3. Signed Docs`) + Google Calendar event sync |
| **Strato Mail (`info@car-agents.de`)** | Business mailbox (Inbox, Sent Items, Drafts) + live SMTP sending |
| **WhatsApp Business Transport** | Currently **Twilio Sandbox** (testing); **Meta Cloud API** already built-in; **Superchat** supported via clean adapter (Section 5) |

---

## 4. End-to-End Feature Summary (What Is Built & Live)

1. **4-Layer AI Email Triage & Phase 1 Approval (`/today`):**
   - **Layer 0 (Hard Rules):** Filters automated/marketing/bulk headers, identifies `mobile.de` / `AutoScout24` / `Kleinanzeigen` buyer relays, and routes invoices (`Rechnung`, `Zahlungsbeleg`, `Zahlungserinnerung`) with payment deadline extraction (§7).
   - **Layer 1 & 2 (Heuristic + Claude Haiku):** Classifies human inquiries into `seller` (§3), `sourcing` (§5, budget optional), `sell_and_source` (§6, linked dual inquiries), `advertised_buyer` (§4, captures buyer price offer, viewing time, and reservation flag), `b2b_cooperation`, `b2b_offer`, `invoice`, or `other`.
   - **Tagging & "Other" Bucket:** Every email receives a structured tag (`Customer Lead`, `B2B`, `Invoice`, `Bank & Finance`, `Marketplace Notice`, `Rental & Vehicle`, `Newsletter`, `System`, `Suspected Spam`, `Misc`) with clickable sub-filters inside the **Other** tab so bank notices and invoices are never buried.
2. **Unified Communications Inbox (`/communications`):**
   - Displays **↓ Received** (full chronological Strato inbox with tag dropdown filter), **↑ Sent** (synced directly from Strato `Sent Items` + CRM outbound replies), and **Draft** (with **`All Drafts` · `AI Drafts` · `Strato Drafts`** sub-filter pills).
3. **B2B & Partner Deals (`/b2b`):** Dedicated pipeline (`NEW`, `CONTACTED`, `NEGOTIATING`, `ACTIVE_PARTNER`, `ARCHIVED`) for dealer/fleet cooperations and service offers.
4. **Bavarian Working-Hours & Holiday Reminder Engine (§10):**
   - Computes all **13 statutory Bavaria (`BY`) public holidays** automatically (`Heilige Drei Könige`, `Fronleichnam`, `Mariä Himmelfahrt`, `Allerheiligen`, etc.).
   - Auto-schedules per-category deadlines (`+2h` advertised buyer, `+4h` seller/sourcing, `+1d` B2B, `+2d` awaiting customer reply), deduplicates §6 combined inquiries, preserves existing reminder timestamps when working hours change, and syncs completion across CRM & WhatsApp (`done <id>`).
5. **Core CRM, Kanban Deals & ROI Profit Calculator:**
   - Lead CRUD, normalized phone-tail & email customer search, duplicate-name disambiguation, 1-click lead-to-project conversion, Kanban stage progression, and Net Broker Profit calculation (`Sale Price - Purchase Price - Expenses - Labor Hours × Rate`).
6. **Clash-Free Meeting Scheduler & Google Calendar Sync (`/calendar`):**
   - Computes Europe/Berlin working-hour free slots, enforces an atomic `HTTP 409` pre-insert double-book & 30-minute offline travel buffer guard, and syncs bookings/reschedules/cancellations to Google Calendar.
7. **OCR (17-Char VIN) & 4 German Contract PDFs (§11):**
   - Extracts fields from German *Fahrzeugschein* / ID cards with 17-character VIN validation (`I/O/Q` → `1/0/0` + length warning) and fills all 4 official PDF templates (`Vermittlungsvertrag B2C Aktiv`, `Vermittlungsvertrag Beschaffung Passiv`, `Kaufvertrag C2C Bilingual`, `Fahrzeug-Übergabeprotokoll`), saving directly to customer Google Drive / Supabase Storage.
8. **WhatsApp Owner Assistant (`1–14` Menu) & Customer Funnel:**
   - **Owner Commands:** `1` Summary, `2` Leads, `3` Deals, `4` Customer Lookup, `5` Schedule Meeting, `6` My Meetings, `7` Upload Doc, `8` Scan Doc (OCR → 1-click Contract PDF), `9` Reset, `10` Today's Inquiries, `11` Mail Queue (`mail send/ok/no/type 1`), `12` B2B Deals, `13` Reminders (`done 1`), `14` Customer Docs (3.5s Drive timeout + instant DB fallback).
   - **Customer Qualification:** Automated German/English BUY & SELL qualification funnel (`HOT` / `WARM` / `COLD` scoring) with strict TwiML caller isolation so internal owner alerts never leak to customers.

---

## 5. WhatsApp Architecture & Switching Guide (Twilio vs. Meta Cloud vs. Superchat)

### 5.1 Provider-Agnostic Architecture
Our WhatsApp codebase is cleanly separated into two layers:
1. **Business Logic (100% Provider-Independent):** `whatsapp_owner.py` (1–14 menu & wizards), `whatsapp_flow.py` (BUY/SELL qualification), `whatsapp_store.py`, and `crm_service.py`.
2. **Transport Adapter Layer (Only 2 files):**
   - Outbound sending: `backend/app/services/whatsapp_service.py`
   - Inbound webhook parsing: `backend/app/services/whatsapp_handler.py` + `backend/app/api/v1/endpoints/whatsapp.py`

> **Key Takeaway:** Switching WhatsApp providers **never** requires rewriting CRM logic, qualification flows, OCR, contracts, or owner commands—only updating the transport adapter or environment variables.

---

### 5.2 Option A — Twilio WhatsApp API *(Currently Active in Sandbox)*
- **Current Use:** Twilio WhatsApp Sandbox (`+1 415 523 8886`) is used for rapid development and live testing (requires sending `join <keyword>` every 72h; trial accounts have a 50 msgs/day cap).
- **How to Upgrade to Twilio Production:**
  1. Upgrade Twilio account from Trial to Pay-as-you-go.
  2. Register a dedicated German phone number (or port an existing business landline/mobile number not currently on the WhatsApp app) in **Twilio Console → Messaging → Senders → WhatsApp Senders**.
  3. Complete **Meta Business Verification** inside Twilio's guided Embedded Signup flow (1–3 business days).
  4. Update `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_WHATSAPP_FROM=+49...` on Render.
- **Effort to Switch:** **0 hours of code** (env vars only).
- **Cost:** Twilio markup (~US\$0.005/message) + Meta conversation fees (~€0.055 utility / €0.136 marketing; first 1,000 service conversations/month free).

---

### 5.3 Option B — Meta WhatsApp Cloud API Direct *(Already Built-In)*
- **How It Works:** Connects directly to Meta's Graph API (`graph.facebook.com/v21.0`) without any third-party middleware.
- **Already Implemented:** `whatsapp_service.py` and `whatsapp.py` **already support Meta Cloud API natively** (including interactive buttons, list pickers, media downloads, and HMAC-SHA256 signature verification).
- **How to Switch from Twilio to Meta Cloud API:**
  1. Create a Meta Business App with **WhatsApp** product in Meta for Developers, attach a dedicated German phone number, and generate a **Permanent System User Access Token**.
  2. Set the Webhook URL in Meta Dashboard to `https://car-agents-backend.onrender.com/api/v1/webhooks/whatsapp` with `WHATSAPP_VERIFY_TOKEN`.
  3. On Render, clear `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` and set `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, and `WHATSAPP_APP_SECRET`.
- **Effort to Switch:** **0 hours of code** (env vars only).
- **Cost:** **€0/month platform fee** — pay only Meta's direct conversation fees (most customer-initiated service chats are free within the 24-hour window).

---

### 5.4 Option C — Superchat (`https://www.superchat.com/`)
**Superchat** is a Berlin-based, DSGVO-focused omnichannel messaging platform popular with German dealerships and SMBs. It combines an official WhatsApp Business API connection with a polished **Shared Team Inbox** (WhatsApp, Email, Instagram, Webchat) and EU/Frankfurt hosting.

#### Pricing & Commercial Terms
- **Superchat Software Subscription:** Typically **€89 – €299+ / month** depending on tier (Basic / Professional / Advanced, team seats, API/webhook access, and automations; usually billed on a **12-month contract**).
- **Meta Conversation Fees:** Charged on top at Meta's standard German rates (Service replies within 24h are largely free; Utility ~€0.055; Marketing ~€0.136).

#### How Superchat Integrates with CAR-AGENTS (Two Recommended Patterns)
1. **Pattern 1 — Superchat as Transport Adapter (Full AI Bot + Owner Commands via Superchat):**
   - **Inbound:** Configure a Superchat Webhook (`message_inbound`) pointing to a new endpoint `POST /api/v1/webhooks/superchat` on Render. The endpoint extracts `contact.identifier` (phone), `body`, and `media_url` and passes them directly into our existing `whatsapp_handler.py`.
   - **Outbound:** Add a `superchat` transport branch in `whatsapp_service.py` calling `POST https://api.superchat.com/v1.0/messages` with header `X-API-KEY: <SUPERCHAT_API_KEY>`.
   - **Dev Effort:** **~1 to 2 days** (including webhook signature check, media download adapter, and unit tests).
   - **Limitation to Note:** Superchat's API uses standard text/template messages rather than Twilio's TwiML inline replies, and interactive button support depends on the Superchat plan tier (our numbered text fallback `1–14` works out of the box!).
2. **Pattern 2 — Hybrid Mode (Recommended if Client Wants Superchat's Team Inbox UI):**
   - Maximilian & his team use **Superchat's mobile/web inbox** directly for human customer WhatsApp conversations and DSGVO double opt-in campaigns.
   - Superchat forwards `message_inbound` / `contact_created` webhooks to CAR-AGENTS Backend (`POST /api/v1/webhooks/superchat`) so every WhatsApp lead, vehicle detail, and follow-up reminder is **automatically synced into CAR-AGENTS CRM**, while the owner assistant (`1–14` commands) runs either on Superchat or on a separate dedicated Meta Cloud API internal number.

---

### 5.5 Side-by-Side Comparison Matrix

| Criterion | Twilio WhatsApp (Prod) | Meta Cloud API (Direct) | Superchat (`superchat.com`) |
| :--- | :--- | :--- | :--- |
| **Platform Monthly Fee** | €0 base (pay-per-msg) | **€0 base** (pay-per-msg) | ~€89 – €299+/mo (12-mo term) |
| **Message Markup** | ~US\$0.005/msg + Meta fee | **Zero markup** (Meta fee only) | Meta fee only |
| **Code Effort to Switch** | **0 days** (already built) | **0 days** (already built) | **1–2 days** (new adapter) |
| **Interactive Buttons / Lists** | Limited (text fallback active) | **Full native buttons & lists** | Depends on tier (text fallback works) |
| **Built-In Team Chat UI** | No (CRM only) | No (CRM only) | **Yes (best-in-class mobile/web inbox)** |
| **EU Hosting & German DSGVO** | US-headquartered (SCCs/DPA) | Meta EU DPA required | **Berlin company, Frankfurt EU servers, built-in DSGVO tools** |
| **Best Fit For** | Fast global API reliability | **Lowest cost + native interactive bot** | **German dealership teams wanting a dedicated multi-agent WhatsApp inbox + DSGVO support** |

> **Recommendation for Client & Manager:**
> - If CAR-AGENTS wants **lowest cost (€0/mo software fee)** and full control inside the CAR-AGENTS CRM + WhatsApp Owner Assistant → **Switch to Meta WhatsApp Cloud API Direct** (0 dev effort).
> - If CAR-AGENTS wants a **German-supported shared team WhatsApp inbox app** for multiple sales agents with built-in DSGVO opt-in workflows → **Adopt Superchat** (confirm API & Webhook access is included in the chosen Superchat tier before signing).

---

## 6. Final Production Deployment & Go-Live Checklist

Complete these steps in order before handing over to full daily client operation:

### Step 1: Hosting & Always-On Infrastructure
- [ ] **Render Backend (`car-agents-backend`):** Upgrade from Free Tier (sleeps after 15 min idle, pausing background IMAP & reminder jobs) to **Render Starter (\$7/month)** so the 5-minute Strato poller and 09:00 Bavarian reminder digest run 24/7 with zero cold-start latency.
- [ ] **Vercel Frontend:** Optionally attach client custom domain (e.g., `crm.car-agents.de`) via Strato DNS `CNAME` record pointing to `cname.vercel-dns.com` (automatic SSL).
- [ ] **Supabase Database:** Enable automated daily database backups (Pro tier recommended for production SLA, \$25/mo) and keep `docs/db/supabase_v3_7_tags.sql` schema version tracked.

### Step 2: Google Workspace (Drive & Calendar) Production Cutover
- [ ] In **Google Cloud Console → APIs & Services → OAuth Consent Screen**, change **Publishing Status** from **`Testing`** to **`In Production`** (eliminates the 7-day refresh token expiration!).
- [ ] Verify Authorized Redirect URI includes `https://car-agents-backend.onrender.com/api/v1/auth/google/callback`.
- [ ] Log into `https://car-agents-omega.vercel.app/profile` and click **Connect Google Drive & Calendar** using Maximilian's CAR-AGENTS Google account.

### Step 3: Strato Email (`info@car-agents.de`) Verification
- [ ] Confirm Render Environment Variables:
  - `IMAP_HOST=imap.strato.de`, `IMAP_PORT=993`, `IMAP_USER=info@car-agents.de`, `IMAP_PASSWORD=<production_password>`
  - `SMTP_HOST=smtp.strato.de`, `SMTP_PORT=465`, `SMTP_USER=info@car-agents.de`, `SMTP_PASSWORD=<production_password>`
  - `EMAIL_AUTO_REPLY=false` (Phase 1 Draft-Only default)
  - `DRY_RUN=false` (ensures owner-approved replies send live via Strato SMTP)
- [ ] Test sending one approved draft reply from `/today` to a test address and confirm delivery + appearance in **Communications → ↑ Sent**.

### Step 4: WhatsApp Production Sender & Owner Numbers
- [ ] Decide between **Meta Cloud API**, **Twilio Production**, or **Superchat** (Section 5).
- [ ] Set `WHATSAPP_OWNER_PHONES` on Render to Maximilian's German mobile number (e.g., `+49...`) and remove developer test numbers after sign-off.
- [ ] Verify webhook URL is registered and test `help` (`1–14`), `10` (`today`), `11` (`mail`), `13` (`reminders`), and a live customer qualification message.

### Step 5: Security, Credentials & DSGVO (GDPR) Compliance
- [ ] **Rotate Portal Credentials & Secrets:** Change default login password (`car01`) and rotate any API keys shared during staging (`ANTHROPIC_API_KEY`, `JWT_SECRET`, `SUPABASE_DB_PASSWORD`, `IMAP_PASSWORD`).
- [ ] **DSGVO / GDPR:** Ensure `car-agents.de` Privacy Policy (*Datenschutzerklärung*) discloses WhatsApp Business API processing, AI-assisted email triage (Anthropic), and cloud hosting (Supabase/Vercel/Render), and execute Data Processing Agreements (AVV/DPA) with each vendor.

---

## 7. Estimated Monthly Production Operating Costs

| Service | Tier | Estimated Monthly Cost | Notes |
| :--- | :--- | :---: | :--- |
| **Render (Backend API)** | Starter (Always-On) | ~€6.50 (\$7) | Eliminates 15-min sleep & keeps cron jobs 24/7 |
| **Vercel (Frontend CRM)** | Hobby / Pro | €0 – €18 | Hobby is free for small teams; Pro \$20/mo for commercial SLA |
| **Supabase (PostgreSQL + Storage)** | Free / Pro | €0 – €23 | Pro (\$25/mo) adds daily backups & 8 GB DB / 100 GB storage |
| **Anthropic Claude AI** | Pay-as-you-go (`Haiku 4.5`) | ~€5 – €15 | Layer 0 rules filter ~80% of noise at €0 token cost |
| **WhatsApp Provider** | Meta Direct / Twilio / Superchat | **€0–€15** *(Meta/Twilio)* or **€89–€299** *(Superchat)* | Plus Meta conversation fees (first 1,000 service chats/mo free) |
| **Strato Mail & Google Workspace** | Existing Client Accounts | €0 additional | Uses existing `info@car-agents.de` & Google Drive/Calendar |
| **Estimated Total (Meta/Twilio)** | | **~€15 – €65 / month** | Ultra-lean operating cost |
| **Estimated Total (with Superchat)** | | **~€105 – €360 / month** | Includes Superchat multi-agent inbox & German support |

---

## 8. Quality Assurance & Live Verification Sign-Off

Before handover, the live system was verified end-to-end across all 8 functional modules:
- **Live Backend Test Suite:** **64 / 64 Passed (100%)** — average latency `793 ms` (see `docs/BACKEND_LIVE_TEST_SHEET.md` & `docs/BACKEND_LIVE_TEST_SHEET_LATEST.csv`).
- **Automated Unit Test Suites:** **34 / 34 Passed (100%)** (`22/22` WhatsApp webhook & qualification tests + `12/12` Email triage & Bavarian holiday reminder tests).
- **Live Data Cleanup & Sync:** Test accounts purged from live Supabase; 60-day Strato Inbox (`837` emails, 100% tagged, 0 null dates), `60` latest Strato `Sent Items`, and live Strato `Drafts` (`6`) verified in production.
