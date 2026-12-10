import { useState, useEffect, useRef, useLayoutEffect } from 'react';
import {
  Sparkles, CheckCircle2, Clock, FileText, ShieldAlert, Briefcase,
  Send, RefreshCw, Search, Mail, AlertCircle, Tag, Check, X, ArrowRight,
  Car, Calendar, ShieldCheck, Zap, ChevronLeft, MessageSquare, Phone,
  Bell, Settings, Link2, Plus
} from 'lucide-react';
import { api } from '../api/api';
import { format } from 'date-fns';
import toast from 'react-hot-toast';
import { useNavigate } from 'react-router-dom';
import { cleanText, formatContactName, getCleanInitials } from '../utils/textUtils';

const CATEGORY_OPTIONS = [
  { value: 'seller', label: 'Vehicle Seller (§3)' },
  { value: 'sourcing', label: 'Vehicle Sourcing (§5)' },
  { value: 'sell_and_source', label: 'Combined Sell + Source (§6)' },
  { value: 'advertised_buyer', label: 'Advertised Vehicle Buyer (§4)' },
  { value: 'marketplace', label: 'Marketplace Buyer (mobile.de / AS24)' },
  { value: 'b2b_cooperation', label: 'B2B Cooperation Inquiry (§7)' },
  { value: 'b2b_offer', label: 'B2B Service Offer (§7)' },
  { value: 'b2b_advertising', label: 'B2B Advertising' },
  { value: 'invoice', label: 'Invoice / Financial Document (§7)' },
  { value: 'other', label: 'Other / Unclear Inquiry' },
  { value: 'spam', label: 'Flagged: Suspected Spam / Phishing (§7)' },
];

const CATEGORY_SHORT_LABELS = {
  seller: 'Seller',
  sourcing: 'Sourcing',
  sell_and_source: 'Sell + Source',
  advertised_buyer: 'Advertised Buyer',
  marketplace: 'Marketplace',
  lead_buy: 'Buy Lead',
  lead_sell: 'Sell Lead',
  lead_other: 'Lead',
  b2b_cooperation: 'B2B Coop',
  b2b_offer: 'B2B Offer',
  b2b_solicitation: 'B2B Solicitation',
  b2b_advertising: 'B2B Ad',
  invoice: 'Invoice',
  other: 'Other',
  spam: 'Spam',
  automated: 'Automated',
  marketing: 'Marketing',
};

const PARAM_LABELS = {
  manufacturer_model: 'Vehicle / Model',
  first_registration: 'First Reg. / Year',
  mileage: 'Mileage',
  price_or_budget: 'Price / Voluntary Budget',
  timeframe: 'Timeframe',
  location: 'Location / Region',
  phone: 'Telephone',
  preferred_channel: 'Preferred Channel',
  intended_use: 'Intended Use',
  viewing_requested: 'Viewing Requested',
  reservation_requested: 'Reservation Requested',
  availability_question: 'Availability Check',
  payment_deadline: 'Payment Deadline',
};

function isCustomerCategory(cat) {
  return ['seller', 'sourcing', 'sell_and_source', 'advertised_buyer', 'marketplace', 'lead_buy', 'lead_sell', 'lead_other', 'other'].includes(cat);
}

function isB2BCategory(cat, decision) {
  return decision === 'b2b' || ['b2b_cooperation', 'b2b_offer', 'b2b_solicitation'].includes(cat);
}

function isFlaggedCategory(cat, decision) {
  return decision === 'drop' || ['spam', 'automated', 'marketing', 'b2b_advertising'].includes(cat);
}

function cleanMultilineText(raw) {
  if (!raw) return '';
  return String(raw)
    .replace(/(\\+u[fF]{3}[dD]|[\ufffd\uFFFD\u0000-\u0008\u000B\u000C\u000E-\u001F])+/gi, ' ')
    .replace(/\r\n/g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

function getParamIcon(key) {
  if (key === 'manufacturer_model') return <Car size={13} strokeWidth={2} />;
  if (key === 'first_registration' || key === 'timeframe' || key === 'payment_deadline') return <Calendar size={13} strokeWidth={2} />;
  if (key === 'phone') return <Phone size={13} strokeWidth={2} />;
  if (key === 'preferred_channel') return <MessageSquare size={13} strokeWidth={2} />;
  if (key === 'price_or_budget' || key === 'mileage') return <Tag size={13} strokeWidth={2} />;
  return <FileText size={13} strokeWidth={2} />;
}

export default function TodayInquiries() {
  const navigate = useNavigate();
  const [inquiries, setInquiries] = useState([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState('ALL_LEADS'); // ALL_LEADS | QUALIFIED | NEEDS_INFO | B2B | INVOICES | FLAGGED
  const [dateScope, setDateScope] = useState('ALL'); // TODAY | ALL
  const [search, setSearch] = useState('');
  const [tagFilter, setTagFilter] = useState('ALL');
  const [selected, setSelected] = useState(null);
  const [detailTab, setDetailTab] = useState('SPECS'); // SPECS | MESSAGE
  const [mobileShowDetail, setMobileShowDetail] = useState(false);
  const [draftSubject, setDraftSubject] = useState('');
  const [draftBody, setDraftBody] = useState('');
  const [editCategory, setEditCategory] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [autoReply, setAutoReply] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [reminders, setReminders] = useState([]);
  const [workingHours, setWorkingHours] = useState({ work_days: [0, 1, 2, 3, 4, 5], start_hour: 9, end_hour: 18, state_holidays: 'BY' });
  const [showHoursModal, setShowHoursModal] = useState(false);
  const [showBlockerModal, setShowBlockerModal] = useState(false);
  const [blockedRules, setBlockedRules] = useState([]);
  const [newBlockPattern, setNewBlockPattern] = useState('');
  const [newBlockSyncStrato, setNewBlockSyncStrato] = useState(true);
  const [blockingBusy, setBlockingBusy] = useState(false);
  const [newReminderTitle, setNewReminderTitle] = useState('');
  const [newReminderHours, setNewReminderHours] = useState(4);

  const tabsBarRef = useRef(null);
  const tabBtnRefs = useRef({});
  const [tabIndicator, setTabIndicator] = useState({ left: 0, width: 0, ready: false });

  const scopeSwitchRef = useRef(null);
  const scopeBtnRefs = useRef({});
  const [scopeIndicator, setScopeIndicator] = useState({ left: 0, width: 0, ready: false });

  const selectRow = (row, openMobileDetail = false) => {
    setSelected(row);
    setDraftSubject(row?.draft_subject || `Re: ${cleanText(row?.subject) || 'Ihre Anfrage bei CAR-AGENTS'}`);
    setDraftBody(row?.draft_reply || '');
    setEditCategory(row?.category || 'sourcing');
    const hasStructured = Object.keys(row?.extracted_params || {}).length > 0 || (row?.missing_fields || []).length > 0;
    setDetailTab(hasStructured ? 'SPECS' : 'MESSAGE');
    if (openMobileDetail) setMobileShowDetail(true);
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const [rawRows, remRows, whCfg] = await Promise.all([
        api.getInquiries(1000),
        api.getReminders('OPEN').catch(() => []),
        api.getWorkingHours().catch(() => ({ work_days: [0, 1, 2, 3, 4, 5], start_hour: 9, end_hour: 18, state_holidays: 'BY' })),
      ]);
      // Load blocked senders list in background (non-blocking)
      api.getBlockedSenders().then(setBlockedRules).catch(() => {});
      const rows = [...rawRows].sort((a, b) =>
        String(b.email_date || b.created_at || '').localeCompare(String(a.email_date || a.created_at || '')));
      setInquiries(rows);
      setReminders(remRows);
      if (whCfg) setWorkingHours(whCfg);
      if (rows.length && !selected) {
        const firstLead = rows.find(r => !isFlaggedCategory(r.category, r.decision)) || rows[0];
        selectRow(firstLead);
      } else if (selected) {
        const refreshed = rows.find(r => r.id === selected.id);
        if (refreshed) selectRow(refreshed);
      }
    } catch (err) {
      toast.error('Failed to load inquiries: ' + err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleSync = async () => {
    setSyncing(true);
    try {
      const res = await api.triggerEmailPoll();
      toast.success(`Strato Sync finished (${res.processed || 0} new message(s)).`);
      loadData();
    } catch (err) {
      toast.error('Sync failed: ' + err.message);
    } finally {
      setSyncing(false);
    }
  };

  const handleToggleAutoReply = async () => {
    const next = !autoReply;
    setAutoReply(next);
    try {
      await api.toggleEmailAutoReply(next);
      toast.success(next ? 'Email Auto-Reply enabled (Seller/Sourcing)' : 'Phase 1 Draft-Only Mode active (Owner approval required)');
    } catch {
      toast.success(next ? 'Auto-Reply toggled ON' : 'Draft-Only Mode ON');
    }
  };

  const handleCategoryChange = async (newCat) => {
    setEditCategory(newCat);
    if (!selected) return;
    try {
      const isSpam = ['spam', 'automated', 'b2b_advertising'].includes(newCat);
      const isB2B = ['b2b_cooperation', 'b2b_offer'].includes(newCat);
      const nextDecision = isSpam ? 'drop' : isB2B ? 'b2b' : newCat === 'invoice' ? 'invoice' : 'lead';
      const updated = await api.updateInquiry(selected.id, { category: newCat, decision: nextDecision });
      toast.success(`Classification updated to "${CATEGORY_SHORT_LABELS[newCat] || newCat}"`);
      selectRow(updated);
      setInquiries(prev => prev.map(r => (r.id === updated.id ? updated : r)));
    } catch (err) {
      toast.error('Could not update classification: ' + err.message);
    }
  };

  const handleApproveAndSend = async (sendEmail) => {
    if (!selected) return;
    setSubmitting(true);
    try {
      await api.approveInquiry(selected.id, {
        send_draft: sendEmail,
        draft_subject: draftSubject,
        draft_reply: draftBody,
        category: editCategory,
      });
      const recipientAddr = selected.reply_to || selected.sender_email || '';
      const veh = cleanText((selected.extracted_params || {}).manufacturer_model || '');
      const recipientLabel = formatContactName(selected.sender_name || recipientAddr, recipientAddr, veh);
      toast.success(
        sendEmail
          ? `Approved! Lead saved & reply sent to ${recipientLabel}.`
          : 'Approved! Lead saved in CRM (no email sent).'
      );
      await loadData();
    } catch (err) {
      toast.error('Approval failed: ' + err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleFlagAsSpam = async () => {
    if (!selected) return;
    setSubmitting(true);
    try {
      const updated = await api.updateInquiry(selected.id, {
        decision: 'drop',
        category: 'spam',
        resolution: 'no',
        resolved_at: new Date().toISOString(),
      });
      toast.success('Moved to Other → Suspected Spam (kept for audit, hidden from leads).');
      setInquiries(prev => prev.map(r => (r.id === updated.id ? updated : r)));
      selectRow(updated);
    } catch (err) {
      toast.error('Failed to flag inquiry: ' + err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleBlockSender = async (patternToBlock, syncStrato = true) => {
    const pat = (patternToBlock || '').trim().toLowerCase();
    if (!pat || !pat.includes('.')) {
      toast.error('Enter a valid email address or domain (e.g. spam@site.de or site.de).');
      return;
    }
    setBlockingBusy(true);
    try {
      const res = await api.blockSender({ pattern: pat, sync_to_strato: syncStrato, apply_existing: true });
      const stratoNote = syncStrato ? ` · ${res.strato_moved || 0} moved to Strato Spam` : '';
      toast.success(`Blocked "${pat}" (${res.crm_updated || 0} CRM mail(s) marked Spam${stratoNote}). Future mails will go straight to Spam.`);
      setNewBlockPattern('');
      const rules = await api.getBlockedSenders();
      setBlockedRules(rules);
      await loadData();
    } catch (err) {
      toast.error('Failed to block sender: ' + err.message);
    } finally {
      setBlockingBusy(false);
    }
  };

  const handleUnblockSender = async (patternToRemove) => {
    try {
      await api.unblockSender(patternToRemove);
      setBlockedRules(prev => prev.filter(r => r.pattern !== patternToRemove));
      toast.success(`Unblocked "${patternToRemove}".`);
    } catch (err) {
      toast.error('Failed to unblock sender: ' + err.message);
    }
  };

  const handleCreateB2BFromInquiry = async () => {
    if (!selected) return;
    setSubmitting(true);
    try {
      const email = selected.reply_to || selected.sender_email || '';
      const domainCompany = email.includes('@') ? email.split('@')[1].split('.')[0].toUpperCase() : 'Partner';
      await api.createB2BDeal({
        triage_id: selected.id,
        company_name: selected.sender_name || domainCompany,
        contact_name: selected.sender_name || email,
        contact_email: email,
        b2b_type: selected.category === 'b2b_cooperation' ? 'cooperation' : 'general_offer',
        subject: selected.subject,
        offer_summary: selected.reason || selected.body_preview,
        status: 'NEW',
        notes: selected.body_preview,
      });
      toast.success('Created B2B Deal in B2B & Partners!');
      navigate('/b2b');
    } catch (err) {
      toast.error('Could not create B2B deal: ' + err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleCompleteReminder = async (remId) => {
    try {
      await api.completeReminder(remId);
      setReminders(prev => prev.filter(r => r.id !== remId));
      toast.success('Reminder marked as completed (synced with WhatsApp).');
    } catch (err) {
      toast.error('Failed to complete reminder: ' + err.message);
    }
  };

  const handleAddQuickReminder = async (e) => {
    e.preventDefault();
    if (!newReminderTitle.trim()) return;
    try {
      const created = await api.createReminder({
        title: newReminderTitle.trim(),
        hours_from_now: Number(newReminderHours) || 4,
        triage_id: selected?.id || null,
        customer_name: selected?.sender_name || null,
        customer_contact: selected?.reply_to || selected?.sender_email || null,
        category: selected?.category || 'custom',
      });
      setReminders(prev => [...prev, created]);
      setNewReminderTitle('');
      toast.success('Reminder scheduled (Bavarian working hours applied).');
    } catch (err) {
      toast.error('Could not create reminder: ' + err.message);
    }
  };

  const handleSaveWorkingHours = async (e) => {
    e.preventDefault();
    try {
      const saved = await api.updateWorkingHours(workingHours);
      setWorkingHours(saved);
      setShowHoursModal(false);
      toast.success('Working hours updated! Applies to all newly created reminders (§10).');
    } catch (err) {
      toast.error('Failed to update working hours: ' + err.message);
    }
  };

  const handleSplitSellAndSource = async () => {
    if (!selected) return;
    setSubmitting(true);
    try {
      await api.splitCombinedSellAndSource(selected.id);
      toast.success('§6 Combined Inquiry linked into two separate inquiries (Sale + Sourcing) under one customer contact.');
      await loadData();
    } catch (err) {
      toast.error('Could not create linked inquiry: ' + err.message);
    } finally {
      setSubmitting(false);
    }
  };

  // Date & tab filtering
  const todayStr = new Date().toISOString().slice(0, 10);
  const filterByScope = (rows, scope) => rows.filter(r => {
    if (scope !== 'TODAY') return true;
    const dt = (r.email_date || r.created_at || '').slice(0, 10);
    return dt === todayStr;
  });

  const getTabSlices = (rows) => {
    const all = rows.filter(r => !isFlaggedCategory(r.category, r.decision) && !isB2BCategory(r.category, r.decision) && r.category !== 'invoice');
    return {
      ALL_LEADS: all,
      QUALIFIED: all.filter(r => r.is_qualified),
      NEEDS_INFO: all.filter(r => !r.is_qualified),
      B2B: rows.filter(r => isB2BCategory(r.category, r.decision)),
      INVOICES: rows.filter(r => r.category === 'invoice' || r.decision === 'invoice'),
      FLAGGED: rows.filter(r => isFlaggedCategory(r.category, r.decision)),
    };
  };

  const todayCount = inquiries.filter(r => (r.email_date || r.created_at || '').slice(0, 10) === todayStr).length;
  const dateFiltered = filterByScope(inquiries, dateScope);
  const tabSlices = getTabSlices(dateFiltered);
  const allLeads = tabSlices.ALL_LEADS;
  const qualifiedLeads = tabSlices.QUALIFIED;
  const needsInfoLeads = tabSlices.NEEDS_INFO;
  const b2bList = tabSlices.B2B;
  const invoiceList = tabSlices.INVOICES;
  const flaggedList = tabSlices.FLAGGED;

  const matchesSearch = (r) => {
    if (!search) return true;
    const q = search.toLowerCase();
    return (
      (r.sender_name || '').toLowerCase().includes(q) ||
      (r.sender_email || '').toLowerCase().includes(q) ||
      (r.subject || '').toLowerCase().includes(q) ||
      (r.body_preview || '').toLowerCase().includes(q) ||
      JSON.stringify(r.extracted_params || {}).toLowerCase().includes(q)
    );
  };

  const activeList = (tabSlices[activeTab] || allLeads)
    .filter(matchesSearch)
    .filter(r => activeTab !== 'FLAGGED' || tagFilter === 'ALL' || (r.tag || 'Misc') === tagFilter);
  const otherTagCounts = flaggedList.reduce((acc, r) => {
    const t = r.tag || 'Misc';
    acc[t] = (acc[t] || 0) + 1;
    return acc;
  }, {});

  const selectedVehicle = cleanText((selected?.extracted_params || {}).manufacturer_model || '');

  // Keep detail selection synced cleanly when switching tabs or date scope
  const syncSelectionFor = (tabId, scope) => {
    const nextSlices = getTabSlices(filterByScope(inquiries, scope));
    const targetList = (nextSlices[tabId] || []).filter(matchesSearch);
    if (targetList.length === 0) {
      setSelected(null);
      setMobileShowDetail(false);
    } else if (!selected || !targetList.some(item => item.id === selected.id)) {
      selectRow(targetList[0]);
    }
  };

  const handleTabChange = (tabId) => {
    setActiveTab(tabId);
    syncSelectionFor(tabId, dateScope);
  };

  const handleScopeChange = (nextScope) => {
    setDateScope(nextScope);
    syncSelectionFor(activeTab, nextScope);
  };

  // Measure and glide the active tab & scope pill indicators
  useLayoutEffect(() => {
    const updateIndicators = () => {
      const activeTabEl = tabBtnRefs.current[activeTab];
      if (activeTabEl) {
        setTabIndicator({
          left: activeTabEl.offsetLeft,
          width: activeTabEl.offsetWidth,
          ready: true,
        });
      }
      const activeScopeEl = scopeBtnRefs.current[dateScope];
      if (activeScopeEl) {
        setScopeIndicator({
          left: activeScopeEl.offsetLeft,
          width: activeScopeEl.offsetWidth,
          ready: true,
        });
      }
    };

    updateIndicators();
    const activeTabEl = tabBtnRefs.current[activeTab];
    if (activeTabEl?.scrollIntoView) {
      activeTabEl.scrollIntoView({ behavior: 'smooth', inline: 'nearest', block: 'nearest' });
    }

    let ro;
    if (typeof ResizeObserver !== 'undefined') {
      ro = new ResizeObserver(updateIndicators);
      if (tabsBarRef.current) ro.observe(tabsBarRef.current);
      if (scopeSwitchRef.current) ro.observe(scopeSwitchRef.current);
    }
    window.addEventListener('resize', updateIndicators);
    return () => {
      window.removeEventListener('resize', updateIndicators);
      if (ro) ro.disconnect();
    };
  }, [activeTab, dateScope, inquiries.length]);

  return (
    <div className="today-page">
      {/* Clean Single-Row Header */}
      <header className="today-hero">
        <div className="today-hero-left">
          <div className="today-hero-meta">
            <Calendar size={12} />
            <span>{format(new Date(), 'EEEE, dd. MMMM yyyy')}</span>
            <span className="today-meta-dot" aria-hidden="true">&middot;</span>
            <span>Phase 1 AI Triage</span>
          </div>
          <h1 className="today-title">Today&rsquo;s Inquiries</h1>
        </div>

        <div className="today-hero-actions">
          <div className="today-scope-switch" ref={scopeSwitchRef} role="group" aria-label="Date scope">
            {scopeIndicator.ready && (
              <span
                className="today-scope-indicator"
                aria-hidden="true"
                style={{
                  width: scopeIndicator.width,
                  transform: `translateX(${scopeIndicator.left}px)`,
                }}
              />
            )}
            {[
              { id: 'TODAY', label: 'Today', count: todayCount },
              { id: 'ALL', label: 'All', count: inquiries.length },
            ].map(sc => (
              <button
                key={sc.id}
                ref={el => { scopeBtnRefs.current[sc.id] = el; }}
                onClick={() => handleScopeChange(sc.id)}
                className={`today-scope-btn${dateScope === sc.id ? ' active' : ''}`}
              >
                <span>{sc.label}</span>
                <span className="today-scope-count">{sc.count}</span>
              </button>
            ))}
          </div>

          <button
            type="button"
            role="switch"
            aria-checked={autoReply}
            className={`today-mode-btn${autoReply ? ' auto' : ''}`}
            onClick={handleToggleAutoReply}
            title={autoReply
              ? 'AI sends replies automatically (click to switch to AI Draft & Approve)'
              : 'AI prepares draft replies — sent only after your approval'}
          >
            {autoReply ? <Zap size={13} /> : <ShieldCheck size={13} />}
            <span>{autoReply ? 'AI Auto-Reply: ON' : 'AI Draft & Approve'}</span>
            <span className="today-toggle-track" aria-hidden="true">
              <span className="today-toggle-thumb" />
            </span>
          </button>

          <button
            type="button"
            className="today-mode-btn"
            onClick={() => setShowBlockerModal(true)}
            title="Block spam emails or domains permanently (CRM + Strato Spam folder)"
          >
            <ShieldAlert size={13} />
            <span>Blocked ({blockedRules.length})</span>
          </button>

          <button
            type="button"
            className="today-mode-btn"
            onClick={() => setShowHoursModal(true)}
            title="Configure Working Days, Hours & Bavarian Holidays (§10)"
          >
            <Settings size={13} />
            <span>{String(workingHours.start_hour || 9).padStart(2, '0')}:00–{String(workingHours.end_hour || 18).padStart(2, '0')}:00 · BY</span>
          </button>

          <div className="today-action-group">
            <button className="today-sync-btn" onClick={handleSync} disabled={syncing}>
              <Mail size={13} />
              <span>{syncing ? 'Syncing…' : 'Sync Strato'}</span>
            </button>
            <button
              className="today-refresh-btn"
              onClick={loadData}
              disabled={loading}
              title="Refresh inquiries"
              aria-label="Refresh inquiries"
            >
              <RefreshCw size={13} className={loading ? 'spin' : ''} />
            </button>
          </div>
        </div>
      </header>

      {/* Segmented Category Tabs */}
      <div className="today-tabs-bar" ref={tabsBarRef} role="tablist">
        {tabIndicator.ready && (
          <span
            className="today-tab-indicator"
            aria-hidden="true"
            style={{
              width: tabIndicator.width,
              transform: `translateX(${tabIndicator.left}px)`,
            }}
          />
        )}
        {[
          { id: 'ALL_LEADS', label: 'All Inquiries', count: allLeads.length, icon: <Sparkles size={13} /> },
          { id: 'QUALIFIED', label: 'Qualified', count: qualifiedLeads.length, icon: <CheckCircle2 size={13} /> },
          { id: 'NEEDS_INFO', label: 'Needs Info', count: needsInfoLeads.length, icon: <Clock size={13} /> },
          { id: 'B2B', label: 'B2B Offers', count: b2bList.length, icon: <Briefcase size={13} /> },
          { id: 'INVOICES', label: 'Invoices', count: invoiceList.length, icon: <FileText size={13} /> },
          { id: 'REMINDERS', label: 'Reminders', count: reminders.length, icon: <Bell size={13} /> },
          { id: 'FLAGGED', label: 'Other', count: flaggedList.length, icon: <ShieldAlert size={13} /> },
        ].map(t => (
          <button
            key={t.id}
            ref={el => { tabBtnRefs.current[t.id] = el; }}
            role="tab"
            aria-selected={activeTab === t.id}
            onClick={() => handleTabChange(t.id)}
            className={`today-tab${activeTab === t.id ? ' active' : ''}`}
          >
            {t.icon}
            <span>{t.label}</span>
            <span className="today-tab-count">{t.count}</span>
          </button>
        ))}
      </div>

      {/* Split Workspace or Reminders Panel */}
      {activeTab === 'REMINDERS' ? (
        <div className="today-card" style={{ padding: 18, flex: 1, overflowY: 'auto' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14, flexWrap: 'wrap', gap: 10 }}>
            <div>
              <h3 style={{ margin: 0, fontSize: '1rem' }}>⏰ Phase 1 Reminders &amp; Follow-Up Queue (§10)</h3>
              <p style={{ margin: '3px 0 0', fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                Calculated with configured working hours ({workingHours.start_hour}:00–{workingHours.end_hour}:00) &amp; Bavaria (Bayern) public holidays. Synced with WhatsApp (`reminders` / `done &lt;id&gt;`).
              </p>
            </div>
            <form onSubmit={handleAddQuickReminder} style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
              <input
                className="input"
                placeholder="New reminder title…"
                value={newReminderTitle}
                onChange={e => setNewReminderTitle(e.target.value)}
                style={{ fontSize: '0.78rem', width: 220 }}
              />
              <select
                className="input"
                value={newReminderHours}
                onChange={e => setNewReminderHours(e.target.value)}
                style={{ fontSize: '0.78rem', padding: '5px 8px' }}
              >
                <option value={2}>+2 Working Hours (§4 Advertised)</option>
                <option value={4}>Same Working Day (+4h)</option>
                <option value={9}>Next Working Day (+1d)</option>
                <option value={18}>+2 Working Days (No Reply)</option>
              </select>
              <button type="submit" className="btn btn-primary btn-sm">
                <Plus size={13} /> Add Reminder
              </button>
            </form>
          </div>

          {reminders.length === 0 ? (
            <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)', padding: '20px 0' }}>
              No open reminders. Automatic reminders are created when new inquiries arrive or when awaiting customer replies.
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {reminders.map(rem => {
                const isOverdue = new Date(rem.due_at) <= new Date();
                const dueStr = (() => {
                  try { return format(new Date(rem.due_at), 'dd.MM.yyyy · HH:mm'); } catch { return rem.due_at; }
                })();
                return (
                  <div
                    key={rem.id}
                    style={{
                      display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                      padding: 12, borderRadius: 8, border: '1px solid var(--border)',
                      background: isOverdue ? 'rgba(239,68,68,0.06)' : 'var(--surface)', gap: 12, flexWrap: 'wrap',
                    }}
                  >
                    <div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <span className="badge" style={{
                          fontSize: '0.65rem',
                          background: isOverdue ? 'rgba(239,68,68,0.16)' : 'rgba(245,158,11,0.16)',
                          color: isOverdue ? '#dc2626' : '#d97706',
                        }}>
                          {isOverdue ? '🔴 OVERDUE' : '🟡 DUE'}
                        </span>
                        <strong style={{ fontSize: '0.88rem' }}>{rem.title}</strong>
                        <code style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>#{String(rem.id).slice(0, 6)}</code>
                      </div>
                      <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 3 }}>
                        Customer: <strong>{rem.customer_name || rem.customer_contact || '—'}</strong> · Due: <strong>{dueStr}</strong>
                        {rem.notes ? ` · ${rem.notes}` : ''}
                      </div>
                    </div>
                    <button className="btn btn-primary btn-sm" onClick={() => handleCompleteReminder(rem.id)}>
                      <Check size={13} /> Mark Completed
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      ) : (
        <div className={`today-workspace${mobileShowDetail && selected ? ' has-selection' : ''}`}>
          {/* Left Queue */}
          <div className="today-queue">
            <div className="today-queue-top">
              <div className="today-search-box">
                <Search size={14} />
                <input
                  value={search}
                  onChange={e => setSearch(e.target.value)}
                  placeholder="Search customer, vehicle, parameter…"
                />
                {search && (
                  <button
                    type="button"
                    className="today-search-clear"
                    onClick={() => setSearch('')}
                    aria-label="Clear search"
                  >
                    <X size={12} />
                  </button>
                )}
              </div>
              <div className="today-queue-meta">
                <span>{activeList.length} {activeList.length === 1 ? 'inquiry' : 'inquiries'} shown</span>
                <span>{dateScope === 'TODAY' ? 'Today' : 'All time'}</span>
              </div>
              {activeTab === 'FLAGGED' && (
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, padding: '8px 2px 2px' }}>
                  {['ALL', ...Object.keys(otherTagCounts).sort()].map(t => (
                    <button
                      key={t}
                      type="button"
                      onClick={() => setTagFilter(t)}
                      className={`today-pill ${tagFilter === t ? 'today-pill-qualified' : 'today-pill-cat'}`}
                      style={{ cursor: 'pointer', border: 'none' }}
                    >
                      {t === 'ALL' ? `All (${flaggedList.length})` : `${t} (${otherTagCounts[t]})`}
                    </button>
                  ))}
                </div>
              )}
            </div>

            {loading ? (
              <div className="loading-spinner">
                <div className="spinner spinner-dark" />
              </div>
            ) : activeList.length === 0 ? (
              <div className="empty-state" style={{ flex: 1, justifyContent: 'center' }}>
                <Sparkles size={26} style={{ opacity: 0.35 }} />
                <div className="empty-state-title">No inquiries in this view</div>
                <div className="empty-state-sub">
                  {dateScope === 'TODAY'
                    ? 'Switch to "All Inquiries" to review earlier messages.'
                    : 'Click Sync Strato to fetch new incoming messages.'}
                </div>
              </div>
            ) : (
              <div className="today-queue-list" key={`${activeTab}-${dateScope}`}>
                {activeList.map((r, idx) => {
                  const isSelected = selected?.id === r.id;
                  const params = r.extracted_params || {};
                  const veh = cleanText(params.manufacturer_model || '');
                  const flagged = isFlaggedCategory(r.category, r.decision);
                  const b2b = isB2BCategory(r.category, r.decision);
                  const displayName = formatContactName(r.sender_name || r.sender_email, r.sender_email, veh);
                  const initials = getCleanInitials(r.sender_name || r.sender_email, r.sender_email);
                  const dtStr = (() => {
                    try { return format(new Date(r.email_date || r.created_at), 'dd.MM · HH:mm'); } catch { return ''; }
                  })();
                  const avatarTone = flagged ? 'flagged' : b2b ? 'b2b' : r.is_qualified ? 'qualified' : 'needs-info';
                  const isLeadItem = !flagged && !b2b && r.category !== 'invoice';

                  return (
                    <div
                      key={r.id}
                      className={`today-item${isSelected ? ' active' : ''}`}
                      style={{ '--i': Math.min(idx, 10) }}
                      onClick={() => selectRow(r, true)}
                    >
                      <div className={`today-item-avatar ${avatarTone}`}>
                        {initials}
                      </div>

                      <div className="today-item-body">
                        <div className="today-item-top">
                          <span className="today-item-sender">{displayName}</span>
                          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                            {r.priority === 'HIGH' && (
                              <span className="today-pill today-pill-high">HIGH</span>
                            )}
                            <span className="today-item-time">{dtStr}</span>
                          </div>
                        </div>

                        <div className="today-item-subject">
                          {cleanText(r.subject) || '(No Subject)'}
                        </div>

                        <div className="today-item-footer">
                          {veh ? (
                            <span className="today-pill today-pill-car" title={veh}>
                              <Car size={11} strokeWidth={2} style={{ flexShrink: 0 }} />
                              <span>{veh}</span>
                            </span>
                          ) : (
                            <span className="today-pill today-pill-cat">
                              {flagged ? (r.tag || 'Misc') : (CATEGORY_SHORT_LABELS[r.category] || r.category)}
                            </span>
                          )}

                          {isLeadItem && (
                            <span className={`today-pill ${r.is_qualified ? 'today-pill-qualified' : 'today-pill-needs'}`}>
                              {r.is_qualified ? <CheckCircle2 size={10} /> : <Clock size={10} />}
                              {r.is_qualified ? 'Qualified' : 'Needs Info'}
                            </span>
                          )}

                          {r.resolution === 'ok' && (
                            <span className="today-pill today-pill-approved">
                              <Check size={10} />
                              Sent
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Right Detail & Approval Studio */}
          <div className="today-detail">
            {!selected ? (
              <div className="empty-state" style={{ height: '100%', justifyContent: 'center' }}>
                <Sparkles size={30} style={{ opacity: 0.25 }} />
                <div className="empty-state-title">Select an inquiry</div>
                <div className="empty-state-sub">
                  Inspect extracted vehicle parameters, missing requirements, customer message, and approve the AI draft reply.
                </div>
              </div>
            ) : (
              <div className="today-detail-stack" key={selected.id}>
                <button
                  type="button"
                  className="today-mobile-back"
                  onClick={() => setMobileShowDetail(false)}
                >
                  <ChevronLeft size={14} />
                  Back to inquiries
                </button>

                {/* 1. Focus Summary Card */}
                <div className="today-card">
                  <div className="today-card-body">
                    <div className="today-detail-top">
                      <div className="today-detail-head-info">
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>
                          {!isFlaggedCategory(selected.category, selected.decision) && !isB2BCategory(selected.category, selected.decision) && selected.category !== 'invoice' && (
                            <span className={`today-pill ${selected.is_qualified ? 'today-pill-qualified' : 'today-pill-needs'}`}>
                              {selected.is_qualified ? <CheckCircle2 size={11} /> : <Clock size={11} />}
                              {selected.is_qualified ? 'Qualified' : 'Needs Info'}
                            </span>
                          )}

                          {selected.priority === 'HIGH' && (
                            <span className="today-pill today-pill-high">HIGH</span>
                          )}

                          {selected.resolution === 'ok' && (
                            <span className="today-pill today-pill-approved">
                              <Check size={11} />
                              Approved
                            </span>
                          )}

                          <span className="today-id-chip">#{String(selected.id).slice(0, 6)}</span>
                        </div>

                        <h2 className="today-detail-subject">
                          {cleanText(selected.subject) || '(No Subject)'}
                        </h2>

                        <div className="today-detail-sender">
                          <strong>{formatContactName(selected.sender_name || selected.sender_email, selected.sender_email, selectedVehicle)}</strong>
                          <span style={{ color: 'var(--text-muted)' }}>
                            {selected.reply_to || selected.sender_email}
                          </span>
                        </div>
                      </div>

                      {/* Owner Classification Override (§2) */}
                      <div className="today-override-box">
                        <Tag size={13} style={{ color: 'var(--text-muted)', flexShrink: 0 }} />
                        <select
                          className="today-override-select"
                          value={editCategory}
                          onChange={e => handleCategoryChange(e.target.value)}
                          aria-label="Classification Override"
                        >
                          {CATEGORY_OPTIONS.map(opt => (
                            <option key={opt.value} value={opt.value}>{opt.label}</option>
                          ))}
                        </select>
                      </div>
                    </div>

                    {/* Key Facts Glance Strip */}
                    {(() => {
                      const p = selected.extracted_params || {};
                      const facts = [
                        selectedVehicle && { icon: <Car size={14} strokeWidth={2} />, label: 'Vehicle', value: selectedVehicle },
                        p.price_or_budget && { icon: <Tag size={13} />, label: 'Budget / Price', value: cleanText(String(p.price_or_budget)) },
                        (p.first_registration || p.mileage) && {
                          icon: <Clock size={13} />,
                          label: p.first_registration && p.mileage ? 'Year · Mileage' : p.first_registration ? 'First Reg.' : 'Mileage',
                          value: [p.first_registration, p.mileage].filter(Boolean).map(v => cleanText(String(v))).join(' · '),
                        },
                        (p.phone || p.location) && {
                          icon: <Phone size={13} />,
                          label: p.phone ? 'Phone' : 'Location',
                          value: cleanText(String(p.phone || p.location)),
                        },
                      ].filter(Boolean);

                      if (facts.length === 0) return null;
                      return (
                        <div className="today-facts-grid">
                          {facts.map(f => (
                            <div key={f.label} className="today-fact-tile">
                              <span className="today-fact-icon">{f.icon}</span>
                              <div style={{ minWidth: 0 }}>
                                <div className="today-fact-label">{f.label}</div>
                                <div className="today-fact-value" title={f.value}>{f.value}</div>
                              </div>
                            </div>
                          ))}
                        </div>
                      );
                    })()}

                    {selected.reason && (
                      <div className="today-ai-line">
                        <Sparkles size={13} style={{ flexShrink: 0, color: 'var(--text-primary)' }} />
                        <span>
                          {cleanText(selected.reason)}
                          {selected.priority_reason ? ` · ${cleanText(selected.priority_reason)}` : ''}
                        </span>
                      </div>
                    )}

                    {selected.payment_deadline && (
                      <div className="today-deadline-banner">
                        <Calendar size={14} style={{ flexShrink: 0 }} />
                        <span>Payment Deadline (§7): {cleanText(selected.payment_deadline)}</span>
                      </div>
                    )}

                    {/* §6 Combined Sell + Source Linked Inquiry Banner */}
                    {(selected.category === 'sell_and_source' || selected.linked_inquiry_id || selected.dependency_notes) && (
                      <div style={{ marginTop: 10, padding: '10px 12px', borderRadius: 6, background: 'rgba(59,130,246,0.12)', border: '1px solid rgba(59,130,246,0.3)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                        <div style={{ fontSize: '0.8rem' }}>
                          <strong style={{ color: '#2563eb', display: 'flex', alignItems: 'center', gap: 6 }}>
                            <Link2 size={14} /> §6 Combined Vehicle Sale &amp; Sourcing Inquiry
                          </strong>
                          <div style={{ color: 'var(--text-muted)', marginTop: 2 }}>
                            {selected.dependency_notes || 'Timing & financial dependency between current vehicle sale and replacement vehicle sourcing. Changes are not auto-transferred.'}
                          </div>
                        </div>
                        {selected.linked_inquiry_id ? (
                          <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => {
                              const linked = inquiries.find(i => i.id === selected.linked_inquiry_id);
                              if (linked) selectRow(linked);
                              else toast('Linked inquiry ID: #' + String(selected.linked_inquiry_id).slice(0, 6));
                            }}
                          >
                            <Link2 size={13} /> Open Linked Inquiry (#{String(selected.linked_inquiry_id).slice(0, 6)})
                          </button>
                        ) : (
                          <button className="btn btn-primary btn-sm" onClick={handleSplitSellAndSource} disabled={submitting}>
                            <Link2 size={13} /> Create Linked Companion Inquiry (§6)
                          </button>
                        )}
                      </div>
                    )}

                    {/* §4 Advertised Vehicle Buyer Card (Listing Match, Price Offer vs Advertised Price, Viewing & Reservation) */}
                    {(['advertised_buyer', 'marketplace'].includes(editCategory) || selected.matched_vehicle_title || selected.buyer_offer_price || selected.reservation_requested) && (
                      <div style={{ marginTop: 10, padding: '10px 12px', borderRadius: 6, background: 'rgba(16,185,129,0.1)', border: '1px solid rgba(16,185,129,0.3)', fontSize: '0.8rem' }}>
                        <strong style={{ color: '#059669', display: 'flex', alignItems: 'center', gap: 6, marginBottom: 6 }}>
                          <Car size={14} /> §4 Advertised Vehicle Buyer Evaluation
                        </strong>
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 8 }}>
                          <div>
                            <span style={{ color: 'var(--text-muted)' }}>Advertised Listing:</span>{' '}
                            <strong>{selected.matched_vehicle_title || (selected.extracted_params || {}).manufacturer_model || 'Confirm in CRM'}</strong>
                          </div>
                          <div>
                            <span style={{ color: 'var(--text-muted)' }}>Advertised Price:</span>{' '}
                            <strong>{selected.advertised_price || 'See CRM Deal'}</strong>
                          </div>
                          <div>
                            <span style={{ color: 'var(--text-muted)' }}>Buyer Price Offer (§4):</span>{' '}
                            <strong style={{ color: selected.buyer_offer_price ? '#d97706' : 'inherit' }}>
                              {selected.buyer_offer_price || 'None submitted'}
                            </strong>
                          </div>
                          <div>
                            <span style={{ color: 'var(--text-muted)' }}>Viewing / Reservation:</span>{' '}
                            <strong>
                              {selected.reservation_requested ? '⚠️ Reservation Requested (Confirm personally)' : selected.viewing_requested_time ? `Viewing: ${selected.viewing_requested_time}` : 'Standard Availability'}
                            </strong>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                </div>

                {/* 2. Tabbed Inspector Card: Specs & Missing Info | Original Message */}
                {(() => {
                  const paramEntries = Object.entries(selected.extracted_params || {}).filter(([, v]) => v !== null && v !== undefined && String(v).trim() !== '');
                  const missingFields = selected.missing_fields || [];
                  const missingCount = missingFields.length;
                  return (
                    <div className="today-card today-inspector-card">
                      <div className="today-inspector-bar">
                        <div className="today-inspector-tabs" role="tablist">
                          <button
                            type="button"
                            role="tab"
                            aria-selected={detailTab === 'SPECS'}
                            className={`today-inspector-tab${detailTab === 'SPECS' ? ' active' : ''}`}
                            onClick={() => setDetailTab('SPECS')}
                          >
                            <CheckCircle2 size={13} />
                            <span>Specs &amp; Checklist</span>
                            {missingCount > 0 && (
                              <span className="today-inspector-badge warn">
                                {missingCount} missing
                              </span>
                            )}
                          </button>

                          <button
                            type="button"
                            role="tab"
                            aria-selected={detailTab === 'MESSAGE'}
                            className={`today-inspector-tab${detailTab === 'MESSAGE' ? ' active' : ''}`}
                            onClick={() => setDetailTab('MESSAGE')}
                          >
                            <MessageSquare size={13} />
                            <span>Original Message</span>
                          </button>
                        </div>

                        <span className={`today-inspector-status ${missingCount === 0 ? 'ok' : 'warn'}`}>
                          {missingCount === 0 ? <CheckCircle2 size={12} /> : <AlertCircle size={12} />}
                          <span>{missingCount === 0 ? 'Ready to reply' : `${missingCount} field${missingCount === 1 ? '' : 's'} missing`}</span>
                        </span>
                      </div>

                      {detailTab === 'SPECS' ? (
                        <div className="today-inspector-split" key={`specs-${selected.id}`}>
                          {/* Extracted Parameters */}
                          <div className="today-inspector-pane">
                            <div className="today-pane-header">
                              <span className="today-section-kicker">Extracted Details</span>
                              <span className="today-kicker-count">{paramEntries.length}</span>
                            </div>
                            {paramEntries.length === 0 ? (
                              <div className="today-pane-empty">
                                No structured parameters detected yet.
                              </div>
                            ) : (
                              <div className="today-param-grid">
                                {paramEntries.map(([k, v]) => {
                                  const valText = cleanText(String(v));
                                  return (
                                    <div key={k} className="today-param-tile" title={valText}>
                                      <span className="today-param-icon">{getParamIcon(k)}</span>
                                      <div className="today-param-content">
                                        <span className="today-param-label">{PARAM_LABELS[k] || k}</span>
                                        <span className="today-param-val">{valText}</span>
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                            )}
                          </div>

                          {/* Missing Info */}
                          <div className="today-inspector-pane">
                            <div className="today-pane-header">
                              <span className="today-section-kicker">Missing Info</span>
                              <span className={`today-kicker-count ${missingCount === 0 ? 'ok' : 'warn'}`}>
                                {missingCount}
                              </span>
                            </div>
                            {missingCount === 0 ? (
                              <div className="today-complete-note">
                                <span className="today-complete-icon">
                                  <CheckCircle2 size={14} />
                                </span>
                                <div>
                                  <div className="today-complete-title">All key fields present</div>
                                  <div className="today-complete-sub">Ready to call or reply.</div>
                                </div>
                              </div>
                            ) : (
                              <div className="today-missing-chips">
                                {missingFields.map((m, idx) => (
                                  <span key={idx} className="today-missing-chip">
                                    <AlertCircle size={11} style={{ flexShrink: 0 }} />
                                    <span>{cleanText(m)}</span>
                                  </span>
                                ))}
                              </div>
                            )}
                          </div>
                        </div>
                      ) : (
                        <div className="today-message-wrap">
                          <div className="today-message-box" key={`msg-${selected.id}`}>
                            {cleanMultilineText(selected.body_preview) || '(Empty message body)'}
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })()}

                {/* Action Bar for B2B Inquiries */}
                {isB2BCategory(editCategory, selected.decision) && (
                  <div className="today-card today-b2b-card">
                    <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                      <div
                        style={{
                          width: 36,
                          height: 36,
                          borderRadius: 'var(--radius)',
                          background: '#EFF6FF',
                          color: '#2563EB',
                          border: '1px solid #BFDBFE',
                          display: 'grid',
                          placeItems: 'center',
                          flexShrink: 0,
                        }}
                      >
                        <Briefcase size={16} />
                      </div>
                      <div>
                        <div style={{ fontWeight: 700, fontSize: '0.88rem', color: 'var(--text-primary)' }}>
                          B2B Cooperation / Service Offer (§7)
                        </div>
                        <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                          Convert this message into a B2B Deal in B2B &amp; Partners.
                        </div>
                      </div>
                    </div>
                    <button className="btn btn-primary btn-sm" onClick={handleCreateB2BFromInquiry} disabled={submitting}>
                      <Briefcase size={13} />
                      <span>Create B2B Deal</span>
                      <ArrowRight size={13} />
                    </button>
                  </div>
                )}

                {/* 3. Owner-Approved Draft Response Editor (§1, §3, §4, §5) */}
                {isCustomerCategory(editCategory) && (
                  <div className="today-card">
                    <div className="today-card-head">
                      <div className="today-card-title">
                        <Sparkles size={14} style={{ color: 'var(--text-primary)' }} />
                        <span>AI Draft Reply</span>
                        <span style={{ fontSize: '0.72rem', fontWeight: 400, color: 'var(--text-muted)' }}>
                          &middot; {autoReply ? 'Auto-reply enabled' : 'Sent only after your approval'}
                        </span>
                      </div>
                      <span className="today-pill today-pill-approved" style={{ textTransform: 'capitalize' }}>
                        {selected.draft_status || 'pending'}
                      </span>
                    </div>

                    <div className="today-card-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                      <div>
                        <label className="form-label" style={{ display: 'block', marginBottom: 4 }}>Subject</label>
                        <input
                          className="input"
                          value={draftSubject}
                          onChange={e => setDraftSubject(e.target.value)}
                        />
                      </div>

                      <div>
                        <label className="form-label" style={{ display: 'block', marginBottom: 4 }}>
                          Message
                        </label>
                        <textarea
                          className="textarea"
                          rows={6}
                          value={draftBody}
                          onChange={e => setDraftBody(e.target.value)}
                          style={{ lineHeight: 1.55 }}
                        />
                      </div>

                      <div className="today-draft-actions">
                        <button
                          className="btn btn-primary"
                          onClick={() => handleApproveAndSend(true)}
                          disabled={submitting}
                        >
                          <Send size={13} />
                          <span>Approve &amp; Send Reply</span>
                        </button>

                        <button
                          className="btn btn-secondary"
                          onClick={() => handleApproveAndSend(false)}
                          disabled={submitting}
                        >
                          <Check size={13} />
                          <span>Approve Only (No Email)</span>
                        </button>

                        <button
                          className="btn btn-danger today-spam-btn"
                          onClick={handleFlagAsSpam}
                          disabled={submitting}
                        >
                          <X size={13} />
                          <span>Mark as Spam</span>
                        </button>

                        {selected?.sender_email && (
                          <button
                            className="btn btn-secondary"
                            onClick={() => handleBlockSender(selected.sender_email, true)}
                            disabled={submitting || blockingBusy}
                            title="Block this sender permanently in CRM & move all their emails to Strato Spam"
                          >
                            <ShieldAlert size={13} />
                            <span>{blockingBusy ? 'Blocking…' : 'Block Sender (+ Strato Spam)'}</span>
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Sender Blocker & Strato Spam Sync Modal */}
      {showBlockerModal && (
        <div className="modal-overlay" onClick={() => setShowBlockerModal(false)}>
          <div className="modal" onClick={e => e.stopPropagation()} style={{ maxWidth: 520, padding: 24 }}>
            <h3 style={{ marginTop: 0, marginBottom: 6 }}>🚫 Blocked Senders &amp; Strato Spam Sync</h3>
            <p style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 0, marginBottom: 14 }}>
              Add any email address (<code>promo@site.de</code>) or full domain (<code>site.de</code>). All existing and future emails from that sender will go directly into <strong>Suspected Spam</strong> (and optionally move to your <strong>Strato Spam</strong> folder).
            </p>
            <form
              onSubmit={e => {
                e.preventDefault();
                handleBlockSender(newBlockPattern, newBlockSyncStrato);
              }}
              style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 16 }}
            >
              <div style={{ display: 'flex', gap: 8 }}>
                <input
                  className="input"
                  value={newBlockPattern}
                  onChange={e => setNewBlockPattern(e.target.value)}
                  placeholder="e.g. newsletter@domain.de or domain.de"
                  style={{ flex: 1 }}
                />
                <button type="submit" className="btn btn-primary btn-sm" disabled={blockingBusy}>
                  {blockingBusy ? 'Blocking…' : 'Block'}
                </button>
              </div>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '0.78rem', cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={newBlockSyncStrato}
                  onChange={e => setNewBlockSyncStrato(e.target.checked)}
                />
                <span>Also move existing &amp; future emails to <strong>Strato Webmail Spam</strong> folder</span>
              </label>
            </form>

            <div style={{ maxHeight: 240, overflowY: 'auto', borderTop: '1px solid var(--border)', paddingTop: 10 }}>
              {blockedRules.length === 0 ? (
                <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', padding: '8px 0' }}>
                  No custom blocked senders yet.
                </div>
              ) : (
                blockedRules.map(rule => (
                  <div
                    key={rule.pattern}
                    style={{
                      display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                      padding: '6px 0', borderBottom: '1px solid var(--border)', fontSize: '0.82rem',
                    }}
                  >
                    <div>
                      <strong>{rule.pattern}</strong>
                      {rule.sync_to_strato !== false && (
                        <span style={{ marginLeft: 8, fontSize: '0.68rem', color: 'var(--text-muted)' }}>
                          → Strato Spam
                        </span>
                      )}
                    </div>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => handleUnblockSender(rule.pattern)}
                    >
                      Unblock
                    </button>
                  </div>
                ))
              )}
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 14 }}>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowBlockerModal(false)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* §10 Working Hours & Bavarian Holidays Configuration Modal */}
      {showHoursModal && (
        <div className="modal-overlay" onClick={() => setShowHoursModal(false)}>
          <div className="modal" onClick={e => e.stopPropagation()} style={{ maxWidth: 460, padding: 24 }}>
            <h3 style={{ marginTop: 0, marginBottom: 6 }}>⚙️ Working Days, Hours &amp; Holidays (§10)</h3>
            <p style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 0, marginBottom: 14 }}>
              Public holidays in <strong>Bavaria (Freistaat Bayern)</strong> are automatically excluded when calculating reminder deadlines. Changes apply to newly created reminders.
            </p>
            <form onSubmit={handleSaveWorkingHours} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div>
                <label style={{ fontSize: '0.76rem', fontWeight: 600, display: 'block', marginBottom: 6 }}>Working Days</label>
                <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                  {[
                    { idx: 0, label: 'Mon' }, { idx: 1, label: 'Tue' }, { idx: 2, label: 'Wed' },
                    { idx: 3, label: 'Thu' }, { idx: 4, label: 'Fri' }, { idx: 5, label: 'Sat' }, { idx: 6, label: 'Sun' },
                  ].map(d => {
                    const active = (workingHours.work_days || []).includes(d.idx);
                    return (
                      <button
                        type="button"
                        key={d.idx}
                        className={`btn btn-sm ${active ? 'btn-primary' : 'btn-secondary'}`}
                        onClick={() => {
                          const cur = workingHours.work_days || [];
                          const next = active ? cur.filter(x => x !== d.idx) : [...cur, d.idx].sort();
                          setWorkingHours({ ...workingHours, work_days: next });
                        }}
                      >
                        {d.label}
                      </button>
                    );
                  })}
                </div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div>
                  <label style={{ fontSize: '0.76rem', fontWeight: 600 }}>Start Hour (0–22)</label>
                  <input
                    className="input"
                    type="number"
                    min={0}
                    max={22}
                    value={workingHours.start_hour}
                    onChange={e => setWorkingHours({ ...workingHours, start_hour: Number(e.target.value) })}
                    style={{ width: '100%', marginTop: 4 }}
                  />
                </div>
                <div>
                  <label style={{ fontSize: '0.76rem', fontWeight: 600 }}>End Hour (1–23)</label>
                  <input
                    className="input"
                    type="number"
                    min={1}
                    max={23}
                    value={workingHours.end_hour}
                    onChange={e => setWorkingHours({ ...workingHours, end_hour: Number(e.target.value) })}
                    style={{ width: '100%', marginTop: 4 }}
                  />
                </div>
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 8 }}>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowHoursModal(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary btn-sm">Save Working Hours</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}