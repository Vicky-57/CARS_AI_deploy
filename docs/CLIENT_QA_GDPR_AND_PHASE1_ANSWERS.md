# CAR-AGENTS — Client Q&A Response: Data Security, GDPR & Phase 1 Status

> **Prepared for:** Maximilian Lorenz (CAR-AGENTS) & Project Management (Jay)  
> **Language:** Simple English (ready to discuss on the call and send as a written summary)  
> **Date:** 09.12.2026

---

## Quick Call Prep Guide (For Jay & Team — Read Before Speaking)

**What Maximilian is really asking & why:**
1. **His #1 concern is German GDPR (DSGVO) liability.** In Germany, fines for sending real customer data outside the EU without signed DPAs (AV-Verträge) and safeguards are taken very seriously.
2. **Important honest catch on Data Location:** Our **staging/test** database is currently on a dev instance (`ap-south-1`), which is fine for test data, **but must NOT be used for real German customer data**. Tell him clearly: *"Before going live with real customer data, we will create CAR-AGENTS' own production accounts in **Frankfurt, Germany (EU)** on Supabase (`eu-central-1`) and Render (`Frankfurt`)."*
3. **Important honest catch on Points 08 & 09 (Voice & Post-Call Notes):** Earlier we paused voice features. Do **not** overpromise on the call — be transparent:
   - Everything for **email triage, manual approval, WhatsApp text/photo assistant (`1–14`), reminders, Bavarian holidays, OCR, 4 contract PDFs, manual time tracking, and financial profit calculator** is **already built and live**.
   - **Voice commands** and a **dedicated post-call text/voice note consolidation card** are **not built yet** — we can add text-note consolidation and/or voice transcription in a short follow-up sprint if he wants them before or right after go-live.
4. **Developer Access (India):** Reassure him that **CAR-AGENTS owns all production accounts**. After handover, Maximilian changes the passwords/keys and revokes developer logins; temporary support access is only granted when Maximilian explicitly approves it.

---

# Written Summary for Maximilian (Ready to Send)

Hi Maximilian,

Thank you for your clear and important questions. Protecting your customers' data and running CAR-AGENTS in full compliance with German GDPR (DSGVO) is a top priority for us. Below is a clear, honest summary of all 12 points — what is already built and ready, and what we will finalize together **before** any real customer data goes into production.

---

## Part A — Data Security & GDPR (DSGVO)

### 01. Data Locations & GDPR Contracts (Providers, EU/Non-EU, DPAs & SCCs)
> **Important:** The current test system is a staging environment. For **Production Go-Live**, we will deploy fresh production instances directly under **CAR-AGENTS' own accounts** in **EU / Frankfurt (Germany)** regions.

| Provider | What It Processes | Production Server Location | EU / Non-EU & GDPR Safeguards |
| :--- | :--- | :--- | :--- |
| **Strato** | Business emails (`info@car-agents.de`) | **Germany (EU)** | German provider; standard Strato AVV (DPA) in Strato customer portal |
| **Supabase** | CRM database (leads, deals, inquiries, reminders), backups & fallback file storage | **Frankfurt, Germany (`eu-central-1`)** *(for Production)* | EU hosting; Supabase DPA + EU Standard Contractual Clauses (SCCs) available |
| **Render** | Backend API & background scheduler (no permanent file storage) | **Frankfurt, Germany (`fra`)** *(for Production)* | EU hosting; Render DPA + SCCs available |
| **Vercel** | Frontend web app (static UI code only — stores no customer DB) | **EU Edge Network** | Vercel DPA + EU-US Data Privacy Framework / SCCs |
| **Google Workspace** | Customer folders (Google Drive) & appointments (Google Calendar) | **EU / Global (Google Workspace)** | Covered by your Google Workspace DPA / Cloud Data Processing Addendum |
| **Anthropic (Claude API)** | Email classification, parameter extraction & OCR vision | **USA (Non-EU)** | Commercial API DPA + SCCs; **no AI training** on API data (details in Point 02) |
| **WhatsApp Provider** *(Twilio / Meta Cloud / Superchat)* | WhatsApp customer & owner messages | **EU (Frankfurt)** if Superchat; **Meta EU/US** if Meta/Twilio | Meta Business DPA / Twilio DPA + SCCs / Superchat German AVV (Frankfurt servers) |

**Action before go-live:** We will provide the direct DPA/AVV signing links for every active provider so your GDPR advisor can review and sign them under CAR-AGENTS' company name.

---

### 02. AI & Customer Information (Claude API)
- **What data is sent to Claude:**
  1. Only emails that pass our local rule filter (**Layer 0 filters ~75–80% of newsletters, system notifications, and spam locally with zero data sent to Claude**).
  2. For unclear human emails, we minimize the payload using `clean_for_ai()`: quoted email histories, links, and long signatures are stripped, and only the sender, subject, and first **900 characters** of the message body are sent.
  3. For document OCR, only the photo/PDF you explicitly choose to scan is sent for field extraction.
- **Retention & AI Training:**
  - We use Anthropic's **Commercial API** (not consumer Claude.ai).
  - Under Anthropic's Commercial API terms, **customer data is NOT used to train AI models**.
  - Anthropic retains API logs temporarily (standard up to 30 days for abuse/safety monitoring) and then deletes them automatically. (Zero Data Retention is also available under Anthropic Enterprise agreements if required.)

---

### 03. Developer Access (Team in India)
- **After Go-Live:** Our team in India will **NOT** have permanent access to CAR-AGENTS' production customer data.
- **How CAR-AGENTS stays in full control:**
  1. All production accounts (Supabase, Render, Vercel, Anthropic, Google, WhatsApp, GitHub) are created under **CAR-AGENTS' own email/ownership**.
  2. Once go-live setup is complete, CAR-AGENTS rotates all passwords/API keys and removes developer accounts from production dashboards.
  3. If future bug fixes or updates are needed, we work on a **separate staging environment with dummy data**. If production access is ever needed for support, CAR-AGENTS grants temporary, time-limited access and revokes it immediately afterward.
  4. Any temporary access during setup or support can be covered by a signed **DPA (AV-Vertrag) + EU Standard Contractual Clauses (SCCs) + NDA** between CAR-AGENTS and our company.

---

### 04. Security & Backups
- **Encryption:**
  - **In Transit:** 100% encrypted via HTTPS / TLS 1.2+ (Vercel, Render, Supabase, Anthropic, WhatsApp) and SSL/TLS for Strato (`IMAP 993`, `SMTP 465`).
  - **At Rest:** Supabase PostgreSQL databases, storage buckets, and backups are encrypted at rest with **AES-256**.
- **Passwords & API Keys:**
  - Portal user passwords are stored hashed with **bcrypt** (never plain text); sessions use signed **JWT tokens**.
  - API keys and email passwords are stored only as encrypted **Environment Variables** on Render (never committed to source code).
- **Permissions & Two-Factor Authentication (2FA):**
  - Infrastructure accounts (Supabase, Render, Vercel, GitHub, Google, Strato) all support **2FA** and should have 2FA enabled under Maximilian's accounts.
  - Inside the CRM Portal, currently there is an Admin login (`car01`) — before go-live we will change the password and can add **2FA / TOTP or Supabase Auth with MFA** + role-based permissions if multiple staff members will log in.
- **Monitoring, Backups & Recovery:**
  - On **Supabase Pro** (recommended for production), automated **daily encrypted backups** (plus optional Point-in-Time Recovery) are included.
  - Before go-live, we will run a **documented restore test** into a test database to confirm recovery works cleanly.

---

### 05. Customer Rights (GDPR Art. 15–21) & Security Incidents
- **Access, Correction, Export, Restriction & Deletion:**
  - **Access & Correction:** Customer profiles, leads, deals, emails, and documents can be searched by name, phone, or email and edited directly in the CRM.
  - **Export & Deletion:** Currently records can be deleted in the CRM/Supabase, and Google Drive customer folders are organized cleanly per customer (`Customer Name_ID`) so deleting a customer folder removes all stored files in one place. Before go-live, we can add a **1-click "Export Customer Data (JSON/CSV)"** and **"GDPR Delete / Anonymize Customer"** admin tool in the CRM so you can fulfill any Art. 15 / Art. 17 request in under 1 minute.
  - **Backups:** Deleted records expire automatically from rolling backups at the end of the backup retention window (e.g., 7–30 days on Supabase Pro).
- **Retention Rules:**
  - Business/tax documents (invoices, contracts) follow German statutory retention (*HGB/AO*, typically 6–10 years) in your Strato/Google Drive archive; general inquiry logs can be purged on a configurable schedule (e.g., 6–12 months for non-converted inquiries).
- **Security Incident Procedure:**
  - If a data breach is detected, we notify CAR-AGENTS immediately (within **24 hours**) with full details of affected records and containment steps so CAR-AGENTS can meet the German GDPR **72-hour reporting deadline** to the Bavarian Data Protection Authority (*BayLDA*).

---

### 06. Outstanding GDPR Preparations (Status & Responsibilities)

| Item | Status | Owner |
| :--- | :---: | :--- |
| Layer 0 local email filter & AI text minimization (`900` chars) | ✅ Complete | Dev Team |
| Read-only Strato IMAP (`BODY.PEEK`), zero auto-deletions, Draft-Only default | ✅ Complete | Dev Team |
| HTTPS/TLS encryption & environment-variable secret storage | ✅ Complete | Dev Team |
| Provision Production **Frankfurt (EU)** Supabase + Render under CAR-AGENTS accounts | ⏳ Open (before go-live) | Dev Team + CAR-AGENTS |
| Rotate all staging passwords/API keys & revoke dev access after handover | ⏳ Open (at go-live) | CAR-AGENTS + Dev Team |
| Sign vendor DPAs / AVVs (Strato, Supabase, Render, Vercel, Google, Anthropic, WhatsApp) | ⏳ Open (before go-live) | CAR-AGENTS (links provided by Dev Team) |
| Update `car-agents.de` Privacy Policy (*Datenschutzerklärung*) & Records of Processing (*Verarbeitungsverzeichnis*) | ⏳ Open (before go-live) | CAR-AGENTS / GDPR Advisor |
| Optional: Add CRM 2FA (MFA) + 1-click GDPR Export/Delete button + Documented Backup Restore Test | ⏳ Open (1–2 days if requested) | Dev Team |

*(We will also provide a written **Data Flow Diagram & Technical/Organizational Measures (TOMs)** sheet for your GDPR advisor.)*

---

## Part B — Phase 1 & Operations

### 07. Lead Qualification (All Agreed Workflows)
- **Status: ✅ Fully Implemented (not just BUY/SELL).**
- The email triage engine classifies every incoming message into all agreed Phase 1 categories:
  1. **Vehicle Seller (§3)** — extracts vehicle, year, mileage, timeframe, location, phone; lists only missing §3 fields.
  2. **Vehicle Sourcing (§5)** — budget is **not** forced as a mandatory initial question.
  3. **Combined Sell + Source / Vehicle Switch (§6)** — automatically detects dual intent and links two separate inquiries (`seller` + `sourcing`) under one shared customer contact while highlighting timing/financial dependencies.
  4. **Advertised Vehicle Buyer (§4)** — matches listed vehicles, captures buyer price offers separately, flags viewing requests & reservation requests, and prioritizes as `HIGH` without sending a long checklist.
  5. **B2B Cooperation & B2B Service Offers (§7)** — routed to the dedicated **B2B & Partners** page (`/b2b`).
  6. **Invoices & Financial Documents (§7)** — detected (`Rechnung`, `Zahlungsbeleg`, `Zahlungserinnerung`) with payment deadline extraction, no customer auto-reply.
  7. **Other / Non-Lead Messages (Newsletters, Bank Notices, System Mails, Suspected Spam)** — never deleted; stored in the **Other** tab with structured tags (`Bank & Finance`, `Marketplace Notice`, `Rental & Vehicle`, `Newsletter`, `System`, `Suspected Spam`, `Misc`) and also fully visible in **Communications**.

---

### 08. CRM Updates & Manual Approval
- **What is ✅ Implemented:**
  - **100% Manual Approval:** `EMAIL_AUTO_REPLY=False` by default. Every customer reply draft requires your personal review and click (**Approve & Send** or **Approve Only**) before anything is sent.
  - **Editable Review Screen:** In **Today's Inquiries (`/today`)**, you can review the original email, extracted parameters, missing fields, change the category (with automatic draft regeneration), edit the reply text, and approve or reclassify in one place.
  - **Contact & Deal Separation:** The CRM distinguishes unapproved **Inquiries** (`/today`), approved **Leads** (`/leads`), and commissioned **Brokerage Projects / Deals** (`/deals`), and supports multiple/linked inquiries per customer (§6) plus duplicate-name disambiguation.
- **What is ⚠️ Not Yet Built (Transparent Status):**
  - **Post-Call Text & Voice Note Consolidation:** Earlier in development, voice features were paused/excluded. Because of that, a dedicated post-call note input where you paste a phone-call note or send a voice memo and receive a single side-by-side conflict/approval card for CRM updates + follow-up tasks is **not built yet**.
  - **Next step:** If you want **text-based** post-call note consolidation (and/or voice transcription via Whisper), we can scope and add this cleanly as a focused Phase 1.1 module.

---

### 09. Internal WhatsApp Assistant
- **What is ✅ Implemented (Text + Photos/PDFs):**
  - Separate internal **Owner Assistant** (restricted strictly to configured `WHATSAPP_OWNER_PHONES`, completely isolated from customer chats) with a **1–14 menu**:
    - `1` Summary, `2` Latest Leads, `3` Active Deals, `4` Customer Lookup (with Drive link), `5` Schedule Meeting (clash-free), `6` My Meetings, `7` Upload Document, `8` Scan Document (OCR → 1-click Contract PDF), `9` Reset, `10` Today's Inquiries, `11` Email Review Queue (`mail send/ok/no/type 1`), `12` B2B Deals, `13` Reminders (`done 1`), `14` Customer Documents.
  - Supports the agreed approval rules (`mail send <id>`, `mail ok <id>`, `mail no <id>`, `mail type <id> <category>`, `convert <lead>`, `stage <client> <stage>`).
- **What is ⚠️ Not Yet Built:**
  - **Voice commands** and **free-form natural-language instructions** (e.g., *"Remind me to call Herr Müller tomorrow at 10"* via voice or free text routed into a CRM approval screen) are **not built yet** — currently the owner assistant operates via structured commands (`1–14` and quick keywords). We can add free-form text/voice command routing if required.

---

### 10. Reminders
- **Status: ✅ Fully Implemented (§10).**
- **Inquiry-Specific Deadlines:** Automatically calculated using working time (`+2 working hours` for advertised vehicle buyers, `+4 working hours` / same day for seller/sourcing/combined, `+1 working day` for B2B, `+2 working days` when awaiting customer reply).
- **Configurable Working Days & Hours:** Editable in `/today` (default Mon–Sat `09:00–18:00`); changing working hours only applies to **new** reminders and leaves existing reminder timestamps untouched.
- **Bavarian Public Holidays (`BY`):** All **13 statutory Bavaria holidays** (including *Heilige Drei Könige*, *Fronleichnam*, *Mariä Himmelfahrt*, *Allerheiligen*) are automatically excluded.
- **CRM ↔ WhatsApp Sync & Overdue Digest:** Completing a reminder in CRM or via WhatsApp (`done 1`) syncs both sides instantly. Due reminders fire **once** individually, and any remaining overdue reminders are bundled into **one daily 09:00 morning summary** (only on working days, only if overdue items exist) instead of repeated alerts.

---

### 11. Other Phase 1 Modules
- **Vehicle Document / Photo OCR:** ✅ **Implemented** — extracts structured fields from German *Fahrzeugschein* and ID photos/PDFs via Claude Vision with automatic 17-character VIN cleanup (`I/O/Q` → `1/0/0`) and length-warning validation.
- **Automatic Pre-Filling of Your 4 Contract Templates:** ✅ **Implemented** — all 4 official German PDF templates (`Vermittlungsvertrag B2C Aktiv`, `Vermittlungsvertrag Beschaffung Passiv`, `Kaufvertrag C2C Bilingual`, `Fahrzeug-Übergabeprotokoll`) are pre-filled automatically from CRM/OCR data and stored in the customer's folder (both via Web Portal and 1-click from WhatsApp after OCR).
- **Manual Time Tracking:** ✅ **Implemented** — project-level manual labor logging in **0.25-hour increments** (`15 min`) with activity descriptions and configurable hourly rate.
- **Manual Financial Management:** ✅ **Implemented** — itemized project expenses + automatic **Net Broker Profit / ROI Calculator** (`Agreed Sale Price − Purchase Price − Total Expenses − Labor Cost`).
- *(Detailed adjustments to any of these modules can be refined together as planned.)*

---

### 12. Ownership & Monthly Running Costs
- **Full Ownership & Independence:**
  - **Yes — 100%.** CAR-AGENTS will own all production accounts (Supabase, Render, Vercel, Anthropic, GitHub repository, Google Workspace, WhatsApp), all databases, all backups, and the complete source code.
  - The platform uses standard, widely adopted open technologies (**React + Vite**, **Python + FastAPI**, **PostgreSQL / Supabase**) with clean documentation, so **any independent development team** can take over and maintain it at any time with zero vendor lock-in.
- **Expected Total Monthly Running Costs (EU Production Setup):**

| Service | Recommended Production Tier | Est. Monthly Cost |
| :--- | :--- | :---: |
| **Supabase (Frankfurt EU DB + Daily Backups)** | Pro | ~€23 (\$25) |
| **Render (Frankfurt EU Backend, Always-On 24/7)** | Starter | ~€6.50 (\$7) |
| **Vercel (Frontend CRM)** | Hobby (or Pro for team SLA) | €0 *(or ~€18 Pro)* |
| **Anthropic Claude API (`Haiku 4.5` + OCR)** | Pay-as-you-go | ~€5 – €15 |
| **WhatsApp Business API** | **Option A:** Meta Cloud API Direct *(€0 platform fee)* <br> **Option B:** Superchat *(EU/Berlin team inbox)* | **€0 – €15** *(Meta)* <br> **€89 – €299+** *(Superchat)* |
| **Strato Mail & Google Workspace** | Existing CAR-AGENTS accounts | €0 additional |
| **Total Monthly Estimate (with Meta Cloud API)** | | **~€35 – €65 / month** |
| **Total Monthly Estimate (with Superchat)** | | **~€125 – €360 / month** |

---

We are happy to walk through every point together in simple English and prepare the Frankfurt EU production accounts and GDPR documentation package right after our call.

Best regards,  
Jay & Team
