/**
 * frontend/src/api/api.js
 * ─────────────────────────────────────────────────────────────────────────
 * CAR-AGENTS Portal v5.0 — API Client
 *
 * Data Layer:
 *   Supabase  → All CRM data (leads, projects, comms, meetings, expenses)
 *   FastAPI   → AI-only (OCR extraction, Whisper transcription)
 * ─────────────────────────────────────────────────────────────────────────
 */
import { createClient } from '@supabase/supabase-js';

// ─── Supabase Client ──────────────────────────────────────────────────────────
const SUPABASE_URL    = import.meta.env.VITE_SUPABASE_URL;
const SUPABASE_ANON   = import.meta.env.VITE_SUPABASE_ANON_KEY;
const AI_URL          = import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_AI_URL || 'http://localhost:9000';

export const supabase = createClient(SUPABASE_URL, SUPABASE_ANON);

// ─── Local AI Service Helper ──────────────────────────────────────────────────
async function aiUpload(path, formData) {
  const res = await fetch(`${AI_URL}${path}`, { method: 'POST', body: formData });
  if (!res.ok) throw new Error(`AI service error: ${res.status}`);
  return res.json();
}

async function aiPost(path, body) {
  const res = await fetch(`${AI_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`AI service error: ${res.status}`);
  return res.json();
}

async function aiGet(path) {
  const res = await fetch(`${AI_URL}${path}`);
  if (!res.ok) throw new Error(`AI service error: ${res.status}`);
  return res.json();
}

async function aiDelete(path) {
  const res = await fetch(`${AI_URL}${path}`, { method: 'DELETE' });
  if (!res.ok) throw new Error(`AI service error: ${res.status}`);
  return res.json();
}

// ─────────────────────────────────────────────────────────────────────────────
// EXPORTED API
// ─────────────────────────────────────────────────────────────────────────────
export const api = {

  // ── Portal Authentication ────────────────────────────────────────────────────
  login: async (userId, password) => {
    const res = await fetch(`${AI_URL}/api/v1/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: userId, password }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || 'Invalid credentials');
    }
    const data = await res.json();
    // Persist token
    localStorage.setItem('car_agents_token', data.access_token);
    return data;
  },

  getToken: () => localStorage.getItem('car_agents_token'),

  // ── Health ──────────────────────────────────────────────────────────────────
  health:   () => supabase.from('leads').select('id', { count: 'exact', head: true }),
  aiHealth: () => fetch(`${AI_URL}/health`).then(r => r.json()),

  // ── LEADS ───────────────────────────────────────────────────────────────────
  getLeads: async (filters = {}) => {
    let q = supabase.from('leads').select('*').order('created_at', { ascending: false });
    if (filters.intent) {
      const upperIntent = String(filters.intent).toUpperCase();
      if (upperIntent.includes('SELL')) {
        q = q.in('intent', ['SELL', 'SELL_INTENT', 'Sell Intent', 'sell']);
      } else if (upperIntent.includes('BUY')) {
        q = q.in('intent', ['BUY', 'BUY_INTENT', 'Buy Intent', 'buy']);
      } else {
        q = q.eq('intent', filters.intent);
      }
    }
    if (filters.status) q = q.eq('status', filters.status);
    const { data, error } = await q;
    if (error) throw error;
    return data;
  },

  getLead: async (id) => {
    const { data, error } = await supabase.from('leads').select('*').eq('id', id).single();
    if (error) throw error;
    return data;
  },

  createLead: async (payload) => {
    const { data, error } = await supabase.from('leads').insert(payload).select().single();
    if (error) throw error;
    return data;
  },

  updateLead: async (id, updates) => {
    const { data, error } = await supabase.from('leads').update({
      ...updates, updated_at: new Date().toISOString()
    }).eq('id', id).select().single();
    if (error) throw error;
    return data;
  },

  deleteLead: async (id) => {
    const { data, error } = await supabase.from('leads').delete().eq('id', id);
    if (error) throw error;
    return data;
  },

  // ── PROJECTS (Buy & Sell Pipelines) ─────────────────────────────────────────
  getProjects: async (projectType = null) => {
    let q = supabase
      .from('projects')
      .select(`*, project_milestones(*), project_expenses(*), project_labor(*)`)
      .order('created_at', { ascending: false });
    if (projectType) q = q.eq('project_type', projectType);
    const { data, error } = await q;
    if (error) throw error;
    return data;
  },

  getProject: async (id) => {
    const { data, error } = await supabase
      .from('projects')
      .select(`*, project_milestones(*), project_expenses(*), project_labor(*)`)
      .eq('id', id)
      .single();
    if (error) throw error;
    return data;
  },

  createProject: async (payload) => {
    const { data, error } = await supabase.from('projects').insert(payload).select().single();
    if (error) throw error;
    return data;
  },

  updateProject: async (id, updates) => {
    const { data, error } = await supabase.from('projects').update({
      ...updates, updated_at: new Date().toISOString()
    }).eq('id', id).select().single();
    if (error) throw error;
    return data;
  },

  generateContract: (projectId, templateType) => aiPost('/api/v1/contracts/generate-pdf', { template_type: templateType, deal_id: projectId }),
  approveAndUploadContract: (customerName, contractFilename, filePath) => aiPost('/api/v1/contracts/approve-and-upload', { customer_name: customerName, contract_filename: contractFilename, file_path: filePath }),
  getProjectDriveFolders: (projectId, clientName) => fetch(`${AI_URL}/api/v1/projects/${projectId}/drive-folders?client_name=${encodeURIComponent(clientName || 'Customer')}`).then(r => r.json()),
  uploadFileToProjectDrive: (projectId, formData) => fetch(`${AI_URL}/api/v1/projects/${projectId}/upload-drive-file`, {
    method: 'POST',
    body: formData
  }).then(r => r.json()),

  // ── CLIENT FORM SESSIONS & DOCUMENTATION ──────────────────────────────────
  createFormSession: (payload) => aiPost('/api/v1/forms/sessions', payload),
  getFormSession:    (id)    => fetch(`${AI_URL}/api/v1/forms/sessions/${id}`).then(r => r.json()),
  saveFormStage:     (id, payload) => fetch(`${AI_URL}/api/v1/forms/sessions/${id}/stage`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  }).then(r => r.json()),
  lookupFormSession: (token) => aiPost('/api/v1/forms/sessions/lookup', { token }),
  getFormSubmissions: (id) => fetch(`${AI_URL}/api/v1/forms/sessions/${id}/submissions`).then(r => r.json()),
  renderTemplate:    (sessionId, templateType) => fetch(`${AI_URL}/api/v1/forms/sessions/${sessionId}/render/${templateType}`, { method: 'POST' }).then(r => r.json()),
  approveTemplate:   (sessionId, templateType) => fetch(`${AI_URL}/api/v1/forms/sessions/${sessionId}/approve/${templateType}`, { method: 'POST' }).then(r => r.json()),
  downloadPdf: (filePath) => `${AI_URL}/api/v1/forms/download?path=${encodeURIComponent(filePath)}`,


  completeMilestone: async (milestoneId) => {
    const { data, error } = await supabase
      .from('project_milestones')
      .update({ is_completed: true, completed_at: new Date().toISOString() })
      .eq('id', milestoneId).select().single();
    if (error) throw error;
    return data;
  },

  // ── EXPENSES ────────────────────────────────────────────────────────────────
  addExpense: async (projectId, payload) => {
    const { data, error } = await supabase
      .from('project_expenses')
      .insert({ project_id: projectId, ...payload })
      .select().single();
    if (error) throw error;
    return data;
  },

  // ── LABOR ───────────────────────────────────────────────────────────────────
  addLabor: async (projectId, payloadOrHours, description = null) => {
    let hours = payloadOrHours;
    let desc = description;
    if (typeof payloadOrHours === 'object' && payloadOrHours !== null) {
      hours = payloadOrHours.hours_spent || payloadOrHours.hours;
      desc = payloadOrHours.activity_description || payloadOrHours.description;
    }
    const numHours = parseFloat(hours);
    if (isNaN(numHours) || numHours <= 0) {
      throw new Error('Labor hours must be greater than 0.');
    }
    const quarterUnits = Math.round(numHours * 4);
    if (Math.abs(numHours - quarterUnits / 4) > 0.001) {
      throw new Error('Labor hours must be in 0.25-hour increments (e.g. 0.25, 0.50, 0.75, 1.00).');
    }

    const { data, error } = await supabase
      .from('project_labor')
      .insert({ project_id: projectId, hours_spent: numHours, activity_description: desc })
      .select().single();
    if (error) throw error;
    return data;
  },

  logLabor: async (projectId, hours, description) => {
    const numHours = parseFloat(hours);
    if (isNaN(numHours) || numHours <= 0) {
      throw new Error('Labor hours must be greater than 0.');
    }
    const quarterUnits = Math.round(numHours * 4);
    if (Math.abs(numHours - quarterUnits / 4) > 0.001) {
      throw new Error('Labor hours must be in 0.25-hour increments (e.g. 0.25, 0.50, 0.75, 1.00).');
    }

    const { data, error } = await supabase
      .from('project_labor')
      .insert({ project_id: projectId, hours_spent: numHours, activity_description: description })
      .select().single();
    if (error) throw error;
    return data;
  },

  // ── COMMUNICATIONS, PHASE 1 INQUIRIES & B2B ─────────────────────────────────
  triggerEmailPoll: () => aiPost('/api/v1/outlook/poll-emails', {}),
  getStratoDrafts: (refresh = false) =>
    aiGet(`/api/v1/outlook/strato-drafts${refresh ? '?refresh=true' : ''}`).then(d => d.drafts || []).catch(() => []),
  getBlockedSenders: () =>
    aiGet('/api/v1/outlook/blocked-senders').then(d => d.rules || []).catch(() => []),
  blockSender: (payload) => aiPost('/api/v1/outlook/blocked-senders', payload),
  unblockSender: (pattern) => aiDelete(`/api/v1/outlook/blocked-senders/${encodeURIComponent(pattern)}`),
  toggleEmailAutoReply: (enabled) => aiPost('/api/v1/outlook/auto-reply-setting', { enabled }),
  getInquiries: async (limit = 200) => {
    const { data, error } = await supabase
      .from('email_triage')
      .select('*')
      .order('email_date', { ascending: false })
      .limit(limit);
    if (error) throw error;
    return data || [];
  },
  updateInquiry: async (id, fields) => {
    const { data, error } = await supabase
      .from('email_triage')
      .update(fields)
      .eq('id', id)
      .select()
      .single();
    if (error) throw error;
    return data;
  },
  approveInquiry: async (id, payload) => {
    // Try backend endpoint first (so Strato SMTP sends draft reply when send_draft=true)
    try {
      return await aiPost(`/api/v1/outlook/inquiries/${id}/approve`, payload);
    } catch {
      // Fallback: direct Supabase lead creation + status update
      const { data: row } = await supabase.from('email_triage').select('*').eq('id', id).single();
      if (!row) throw new Error('Inquiry not found');
      const cat = payload.category || row.category || 'sourcing';
      const intent = (cat === 'seller' || cat === 'lead_sell') ? 'SELL_INTENT' : 'BUY_INTENT';
      const contactEmail = row.reply_to || row.sender_email;
      const { data: lead } = await supabase.from('leads').insert({
        name: row.sender_name || contactEmail,
        email: contactEmail,
        phone: (row.extracted_params || {}).phone || null,
        intent,
        channel: 'STRATO_EMAIL',
        status: row.is_qualified ? 'QUALIFIED' : 'NEW',
        is_qualified: Boolean(row.is_qualified),
        notes: `[Phase 1 Approved — ${cat}] Subject: ${row.subject || ''}\n\n${row.body_preview || ''}`,
      }).select().single();
      const updated = await api.updateInquiry(id, {
        category: cat,
        decision: 'lead',
        lead_id: lead?.id || null,
        draft_subject: payload.draft_subject ?? row.draft_subject,
        draft_reply: payload.draft_reply ?? row.draft_reply,
        draft_status: payload.send_draft ? 'sent' : 'approved_no_send',
        resolution: 'ok',
        resolved_at: new Date().toISOString(),
      });
      return { inquiry: updated, lead_id: lead?.id, email_sent: false };
    }
  },
  getB2BDeals: async () => {
    const { data, error } = await supabase
      .from('b2b_deals')
      .select('*')
      .order('created_at', { ascending: false });
    if (error) throw error;
    return data || [];
  },
  createB2BDeal: async (payload) => {
    const { data, error } = await supabase
      .from('b2b_deals')
      .insert(payload)
      .select()
      .single();
    if (error) throw error;
    if (payload.triage_id) {
      await supabase.from('email_triage').update({
        decision: 'b2b',
        resolution: 'ok',
        resolved_at: new Date().toISOString(),
      }).eq('id', payload.triage_id);
    }
    return data;
  },
  updateB2BDeal: async (id, fields) => {
    const { data, error } = await supabase
      .from('b2b_deals')
      .update({ ...fields, updated_at: new Date().toISOString() })
      .eq('id', id)
      .select()
      .single();
    if (error) throw error;
    return data;
  },
  deleteB2BDeal: async (id) => {
    const { error } = await supabase.from('b2b_deals').delete().eq('id', id);
    if (error) throw error;
    return true;
  },
  getReminders: async (status = 'OPEN') => {
    let q = supabase.from('crm_reminders').select('*').order('due_at', { ascending: true });
    if (status && status !== 'ALL') q = q.eq('status', status);
    const { data, error } = await q.limit(100);
    if (error) throw error;
    return data || [];
  },
  createReminder: async (payload) => {
    try {
      const res = await aiPost('/api/v1/outlook/reminders', payload);
      return res.reminder;
    } catch {
      const due = payload.due_at || new Date(Date.now() + (payload.hours_from_now || 4) * 3600000).toISOString();
      const { data, error } = await supabase.from('crm_reminders').insert({
        title: payload.title,
        due_at: due,
        reminder_type: payload.reminder_type || 'custom',
        triage_id: payload.triage_id || null,
        customer_name: payload.customer_name || null,
        customer_contact: payload.customer_contact || null,
        category: payload.category || null,
        notes: payload.notes || null,
        status: 'OPEN',
      }).select().single();
      if (error) throw error;
      return data;
    }
  },
  completeReminder: async (id) => {
    try {
      const res = await aiPost(`/api/v1/outlook/reminders/${id}/complete`, {});
      return res.reminder;
    } catch {
      const { data, error } = await supabase.from('crm_reminders').update({
        status: 'COMPLETED',
        completed_at: new Date().toISOString(),
        completed_via: 'CRM',
      }).eq('id', id).select().single();
      if (error) throw error;
      return data;
    }
  },
  getWorkingHours: async () => {
    const { data } = await supabase.from('crm_working_hours').select('*').eq('id', 'default').single();
    return data || { id: 'default', work_days: [0, 1, 2, 3, 4, 5], start_hour: 9, end_hour: 18, state_holidays: 'BY' };
  },
  updateWorkingHours: async (payload) => {
    const { data, error } = await supabase.from('crm_working_hours').upsert({
      id: 'default',
      work_days: payload.work_days,
      start_hour: Number(payload.start_hour),
      end_hour: Number(payload.end_hour),
      timezone: 'Europe/Berlin',
      state_holidays: 'BY',
      updated_at: new Date().toISOString(),
    }).select().single();
    if (error) throw error;
    return data;
  },
  splitCombinedSellAndSource: async (triageId) => {
    return aiPost(`/api/v1/outlook/inquiries/${triageId}/split-sell-source`, {});
  },
  getCommunications: async (filters = {}) => {
    let q = supabase.from('communications').select('*').order('timestamp', { ascending: false });
    if (filters.channel) q = q.eq('channel', filters.channel);
    if (filters.lead_id) q = q.eq('lead_id', filters.lead_id);
    const { data: commsData } = await q.limit(100);

    // Also fetch email_conversations table safely
    let emailItems = [];
    try {
      let eq = supabase.from('email_conversations').select('*').order('created_at', { ascending: false });
      if (filters.lead_id) eq = eq.eq('lead_id', filters.lead_id);
      const res = await eq.limit(100);
      if (res && res.data && !res.error) {
        emailItems = res.data.map(ec => ({
          id: ec.id,
          lead_id: ec.lead_id,
          channel: 'STRATO_EMAIL',
          sender_name: ec.direction === 'inbound' ? (ec.from_email || 'Client') : 'CAR-AGENTS Team',
          sender_contact: ec.direction === 'inbound' ? ec.from_email : ec.to_email,
          from_email: ec.from_email,
          to_email: ec.to_email,
          direction: ec.direction,
          qualification_stage: ec.qualification_stage || 'uncontacted',
          subject: (ec.subject || '').replace(/[\ufffd\uFFFD]+/g, ' '),
          body: (ec.body_preview || '').replace(/[\ufffd\uFFFD]+/g, ' '),
          is_inbound: ec.direction === 'inbound',
          intent: ec.intent,
          ai_summary: `Qualification Stage: ${ec.qualification_stage || 'uncontacted'}`,
          timestamp: ec.created_at || new Date().toISOString()
        }));
      }
    } catch (e) {
      // Ignore if table doesn't exist yet
    }

    const commsList = commsData || [];
    const combined = [...commsList, ...emailItems];

    // Deduplicate by message body/subject/id
    const seen = new Set();
    let unique = [];
    for (const item of combined) {
      const key = `${(item.sender_contact || '').toLowerCase()}::${(item.subject || '').toLowerCase()}::${(item.body || '').slice(0, 30)}`;
      if (!seen.has(key)) {
        seen.add(key);
        unique.push(item);
      }
    }

    // STRICT SCOPING: If client_email filter is provided, ONLY return emails associated with this client (CA-002)
    const targetEmail = (filters.client_email || '').toLowerCase().trim();
    if (targetEmail) {
      unique = unique.filter(item => {
        const contact = (item.sender_contact || '').toLowerCase();
        return contact === targetEmail || contact.includes(targetEmail);
      });
    }

    unique.sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
    return unique;
  },

  // ── MEETINGS / CALENDAR ─────────────────────────────────────────────────────
  getMeetings: async () => {
    const { data, error } = await supabase
      .from('meetings')
      .select('*')
      .order('start_time', { ascending: true });
    if (error) throw error;
    return data;
  },

  createMeeting: async (payload) => {
    const { data, error } = await supabase.from('meetings').insert(payload).select().single();
    if (error) throw error;
    return data;
  },

  updateMeeting: async (id, updates) => {
    const { data, error } = await supabase.from('meetings').update(updates).eq('id', id).select().single();
    if (error) throw error;
    return data;
  },

  deleteMeeting: async (id) => {
    const { error } = await supabase.from('meetings').delete().eq('id', id);
    if (error) throw error;
  },

  /**
   * Conflict engine.
   */
  checkMeetingConflicts: async ({ start_time, end_time, location_type = 'ONLINE', exclude_id = null }) => {
    const isOnsite = location_type === 'OFFLINE_ONSITE';
    const bufferMs = isOnsite ? 30 * 60 * 1000 : 0;
    const start = new Date(start_time);
    const end   = new Date(end_time);

    const checkStart = new Date(start.getTime() - bufferMs).toISOString();
    const checkEnd   = new Date(end.getTime()   + bufferMs).toISOString();
    const { data, error } = await supabase
      .from('meetings')
      .select('id, title, client_name, start_time, end_time, location_type')
      .lt('start_time', checkEnd)
      .gt('end_time', checkStart);
    if (error) throw error;

    const meetings = (data || []).filter(m => m.id !== exclude_id);
    const overlaps = [];
    const bufferClashes = [];

    for (const m of meetings) {
      const mStart = new Date(m.start_time);
      const mEnd   = new Date(m.end_time);
      const isOverlap = mStart < end && mEnd > start;
      if (isOverlap) {
        overlaps.push(m);
        continue;
      }
      const withinStartBuffer = mEnd >= new Date(start.getTime() - bufferMs) && mEnd <= start;
      const withinEndBuffer   = mStart <= new Date(end.getTime() + bufferMs) && mStart >= end;
      if (isOnsite && (withinStartBuffer || withinEndBuffer)) {
        bufferClashes.push(m);
      }
    }

    return {
      has_overlap: overlaps.length > 0,
      overlapping_meetings: overlaps,
      has_buffer_clash: bufferClashes.length > 0,
      buffer_clash_meetings: bufferClashes,
      buffer_minutes: isOnsite ? 30 : 0,
    };
  },

  // ── PIPELINE SUMMARY (Dashboard) ────────────────────────────────────────────
  getPipelineSummary: async () => {
    const yesterday = new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString();
    const [newLeads, sellProjects, buyProjects, allProjects] = await Promise.all([
      supabase.from('leads').select('id', { count: 'exact', head: true }),
      supabase.from('projects').select('id', { count: 'exact', head: true }).eq('project_type', 'SELL').neq('status', 'COMPLETED'),
      supabase.from('projects').select('id', { count: 'exact', head: true }).eq('project_type', 'BUY').neq('status', 'COMPLETED'),
      supabase.from('projects').select('id, client_name, project_type, updated_at, status').lt('updated_at', yesterday).neq('status', 'COMPLETED'),
    ]);
    return {
      new_leads_24h:      newLeads.count || 0,
      active_sell_deals:  sellProjects.count || 0,
      active_buy_deals:   buyProjects.count || 0,
      inactive_deals:     (allProjects.data || []).slice(0, 5),
    };
  },

  // ── OCR (Local FastAPI AI Services) ─────────────────────────────────────────
  extractClientDetails: (formData) => aiUpload('/api/ocr/client-details', formData),
  extractVehicleSpecs:  (formData) => aiUpload('/api/ocr/vehicle-specs', formData),
  classifyIntent:       (message)  => aiPost('/classify-intent', { message }),

  // ── GOOGLE WORKSPACE OAUTH2 (DRIVE + CALENDAR) ────────────────────────────
  googleAuthUrl: () => {
    const origin = typeof window !== 'undefined' ? window.location.origin : '';
    return fetch(`${AI_URL}/api/v1/auth/google/url?frontend_origin=${encodeURIComponent(origin)}`).then(r => r.json());
  },
  googleAuthStatus: () => fetch(`${AI_URL}/api/v1/auth/google/status`).then(r => r.json()),
  syncGoogleWorkspace: () => aiPost('/api/v1/auth/google/sync', {}),

  getGoogleCalendarEvents: (timeMin, timeMax) => {
    const params = new URLSearchParams();
    if (timeMin) params.append('time_min', timeMin);
    if (timeMax) params.append('time_max', timeMax);
    return fetch(`${AI_URL}/api/v1/meetings/google-events?${params}`).then(r => r.json());
  },
  checkGoogleFreeBusy: (startIso, endIso) =>
    aiPost('/api/v1/meetings/google-freebusy', { start_time: startIso, end_time: endIso }),
  syncMeeting: (meetingId) => aiPost(`/api/v1/meetings/${meetingId}/sync-google`, {}),
  unsyncMeeting: (meetingId) =>
    fetch(`${AI_URL}/api/v1/meetings/${meetingId}/sync-google`, { method: 'DELETE' }).then(r => r.json()),

  getOutlookCalendarEvents: (timeMin, timeMax) => {
    const params = new URLSearchParams();
    if (timeMin) params.append('time_min', timeMin);
    if (timeMax) params.append('time_max', timeMax);
    return fetch(`${AI_URL}/api/v1/outlook/events?${params}`).then(r => r.json());
  },

  // Conflict engine: checks Supabase meetings + Outlook calendar
  checkConflict: async (startIso, endIso, isOnsite) => {
    const AI_URL_local = import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_AI_URL || 'http://localhost:9000';
    
    // Check Outlook conflict
    let outlookResult = null;
    try {
      const res = await fetch(`${AI_URL_local}/api/v1/outlook/check-conflict`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          proposed_datetime: startIso,
          duration_minutes: Math.max(15, Math.round((new Date(endIso) - new Date(startIso)) / 60000)),
          travel_buffer_minutes: isOnsite ? 30 : 0
        }),
      });
      if (res.ok) outlookResult = await res.json();
    } catch (e) {
      console.warn('Outlook conflict check warning:', e);
    }

    // Check Supabase meetings for overlap
    const buffer = isOnsite ? 30 * 60 * 1000 : 0;
    const start = new Date(startIso);
    const end = new Date(endIso);
    const checkStart = new Date(start.getTime() - buffer).toISOString();
    const checkEnd = new Date(end.getTime() + buffer).toISOString();
    const { data } = await supabase
      .from('meetings')
      .select('id, title, client_name, start_time, end_time, location_type')
      .lt('start_time', checkEnd)
      .gt('end_time', checkStart);
    
    const overlaps = (data || []).filter(m => new Date(m.start_time) < end && new Date(m.end_time) > start);
    const hasOutlookConflict = outlookResult?.conflict || false;

    return {
      has_conflict: overlaps.length > 0 || hasOutlookConflict,
      has_overlap: overlaps.length > 0 || hasOutlookConflict,
      overlapping_meetings: overlaps,
      has_buffer_clash: isOnsite && (data || []).length > overlaps.length,
      buffer_clash_meetings: [],
      outlook_conflict: outlookResult
    };
  },

  // ── REALTIME SUBSCRIPTIONS ───────────────────────────────────────────────────
  subscribeToLeads: (callback) =>
    supabase.channel('leads-changes')
      .on('postgres_changes', { event: '*', schema: 'public', table: 'leads' }, callback)
      .subscribe(),

  subscribeToProjects: (callback) =>
    supabase.channel('projects-changes')
      .on('postgres_changes', { event: '*', schema: 'public', table: 'projects' }, callback)
      .subscribe(),
};
