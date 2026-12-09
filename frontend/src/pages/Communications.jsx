import { useState, useEffect } from 'react';
import { Mail, MessageSquare, Search, MessageCircle, User, Sparkles, RefreshCw, CheckCircle2, ChevronLeft, Send, ExternalLink, X, UserPlus } from 'lucide-react';
import { api } from '../api/api';
import { format } from 'date-fns';
import EmailViewCard from '../components/EmailViewCard';
import toast from 'react-hot-toast';
import { formatContactName } from '../utils/textUtils';

function getAvatar(contact) {
  const ch = (contact.channel || '').toUpperCase();
  if (ch === 'TELEGRAM') return { cls: 'avatar-telegram', icon: <Send size={15} /> };
  if (ch === 'EMAIL' || ch === 'OUTLOOK_EMAIL' || ch === 'STRATO_EMAIL') return { cls: 'avatar-email', icon: <img src="/assets/mail (1).png" alt="Email" style={{ width: 24, height: 24, objectFit: 'contain' }} /> };
  return { cls: 'avatar-default', icon: <User size={15} /> };
}

function formatTs(iso) {
  try { return format(new Date(iso), 'dd.MM · HH:mm'); } catch { return ''; }
}

const SPAM_PATTERNS = [
  'facebookmail.com', 'service.tiktok.com', 'stripe.com', 'skool.com',
  'amazon.de', 'business.amazon.de', 'commerzbank.com', 'paypal.de',
  'rtm.autoscout24.com', 'trit.io', 'custcomm.dhl.de', 'service@strato.com',
  'support@finanzcheckpro.de', 'edpvovo7.fqj', 'doctolib'
];

function isSpamMessage(c) {
  if (c.triage_flagged) return true;
  const email = (c.sender_contact || '').toLowerCase();
  const name = (c.sender_name || '').toLowerCase();
  return SPAM_PATTERNS.some(p => email.includes(p) || name.includes(p));
}

function cleanText(raw) {
  if (!raw) return '';
  let str = String(raw).replace(/[\ufffd\uFFFD\u0000-\u0008\u000B\u000C\u000E-\u001F]+/g, ' ');
  if (/<[a-z][\s\S]*>/i.test(str)) {
    try {
      const doc = new DOMParser().parseFromString(str, 'text/html');
      doc.querySelectorAll('style, script, head, meta, link, noscript, svg').forEach(s => s.remove());
      str = doc.body.textContent || doc.body.innerText || '';
    } catch {
      str = str.replace(/<style[\s\S]*?<\/style>/gi, '')
        .replace(/<script[\s\S]*?<\/script>/gi, '')
        .replace(/<[^>]+>/g, ' ');
    }
  }
  return str.replace(/\s+/g, ' ').trim();
}

function cleanBodyDisplay(raw) {
  if (!raw) return '—';
  let str = String(raw).replace(/[\ufffd\uFFFD]+/g, ' ');
  if (/<[a-z][\s\S]*>/i.test(str)) {
    try {
      const doc = new DOMParser().parseFromString(str, 'text/html');
      doc.querySelectorAll('style, script, head, meta, link, noscript, svg').forEach(s => s.remove());
      const clean = doc.body.innerText || doc.body.textContent || '';
      return clean.replace(/\n\s*\n\s*\n+/g, '\n\n').trim();
    } catch {
      return str.replace(/<style[\s\S]*?<\/style>/gi, '')
        .replace(/<script[\s\S]*?<\/script>/gi, '')
        .replace(/<[^>]+>/g, ' ')
        .replace(/\s+/g, ' ').trim();
    }
  }
  return str.trim();
}

const EXCLUDED_DRAFT_CATEGORIES = new Set(['spam', 'automated', 'marketing', 'b2b_advertising']);

function isDraftInquiry(row) {
  if (!row) return false;
  if (!row.draft_reply || !String(row.draft_reply).trim()) return false;
  if (row.decision === 'drop' || row.resolution === 'no') return false;
  const cat = (row.category || '').toLowerCase();
  if (EXCLUDED_DRAFT_CATEGORIES.has(cat)) return false;
  const status = (row.draft_status || 'pending').toLowerCase();
  if (status !== 'pending' && status !== 'send_failed') return false;
  const contact = row.reply_to || row.sender_email || '';
  if (isSpamMessage({ sender_contact: contact, sender_name: row.sender_name })) return false;
  return true;
}

export default function Communications() {
  const [contacts, setContacts] = useState([]);
  const [drafts, setDrafts] = useState([]);
  const [thread, setThread] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [threadLoading, setThreadLoading] = useState(false);
  const [converting, setConverting] = useState(false);
  const [convertedMap, setConvertedMap] = useState({});
  const [filter, setFilter] = useState('EMAIL');
  const [directionFilter, setDirectionFilter] = useState('INBOUND'); // 'INBOUND' | 'OUTBOUND' | 'DRAFT' | 'ALL'
  const [draftSourceFilter, setDraftSourceFilter] = useState('ALL'); // 'ALL' | 'AI' | 'STRATO'
  const [showSpam, setShowSpam] = useState(false);
  const [tagFilter, setTagFilter] = useState('ALL');
  const [search, setSearch] = useState('');
  const [pollingEmail, setPollingEmail] = useState(false);
  const [showTelegramModal, setShowTelegramModal] = useState(false);

  const loadCommunications = async () => {
    setLoading(true);
    try {
      // Load fast Supabase data first so the page renders in <300ms even if Render is waking up
      const [supabaseComms, existingLeads, triageInquiries] = await Promise.all([
        api.getCommunications().catch(() => []),
        api.getLeads().catch(() => []),
        api.getInquiries(1000).catch(() => []),
      ]);

      const leadEmailSet = new Set(existingLeads.map(l => (l.email || '').toLowerCase()));
      const initialConvertedMap = {};
      const seenKeys = new Set();
      const uniqueContacts = [];

      for (const c of supabaseComms) {
        const dir = c.is_inbound === false ? 'out' : 'in';
        const key = `${dir}::${(c.sender_contact || '').toLowerCase()}::${(c.subject || '').toLowerCase().trim()}::${(c.body || '').slice(0, 25)}`;
        if (!seenKeys.has(key)) {
          seenKeys.add(key);
          uniqueContacts.push(c);
          if (c.lead_id || leadEmailSet.has((c.sender_contact || '').toLowerCase())) {
            initialConvertedMap[c.id] = true;
          }
        }
      }

      // Merge Phase 1 inbound Strato emails from email_triage so received emails
      // appear immediately in Communications (both non-spam and under the Spam toggle)
      for (const row of triageInquiries) {
        if ((row.message_id || '').endsWith('#sourcing')) continue; // skip §6 synthetic companion duplicate
        const senderAddr = (row.reply_to || row.sender_email || '').trim();
        const subj = row.subject || '';
        const bodyTxt = row.body_preview || '';
        const key = `in::${senderAddr.toLowerCase()}::${subj.toLowerCase().trim()}::${bodyTxt.slice(0, 25)}`;
        if (!seenKeys.has(key)) {
          seenKeys.add(key);
          const cat = (row.category || '').toLowerCase();
          const flagged = row.decision === 'drop' || EXCLUDED_DRAFT_CATEGORIES.has(cat);
          const itemId = `triage_in_${row.id}`;
          uniqueContacts.push({
            id: itemId,
            triage_id: row.id,
            lead_id: row.lead_id || null,
            channel: 'STRATO_EMAIL',
            sender_name: row.sender_name || senderAddr || 'Unknown',
            sender_contact: senderAddr,
            subject: subj,
            body: bodyTxt,
            is_inbound: true,
            triage_flagged: flagged,
            tag: row.tag || 'Misc',
            category: row.category,
            intent: row.intent,
            ai_summary: row.reason || null,
            timestamp: row.email_date || row.created_at || new Date().toISOString(),
          });
          if (row.lead_id || leadEmailSet.has(senderAddr.toLowerCase())) {
            initialConvertedMap[itemId] = true;
          }
        }
      }

      uniqueContacts.sort((a, b) => new Date(b.timestamp || 0) - new Date(a.timestamp || 0));

      const seenDraftKeys = new Set();
      const aiDrafts = [];
      for (const row of triageInquiries) {
        if (!isDraftInquiry(row)) continue;
        const recipientEmail = (row.reply_to || row.sender_email || '').trim();
        const recipientName = cleanText(row.sender_name) || recipientEmail || 'Unknown';
        const draftSubject = row.draft_subject || `Re: ${cleanText(row.subject) || 'Ihre Anfrage bei CAR-AGENTS'}`;
        const dKey = `${recipientEmail.toLowerCase()}::${draftSubject.toLowerCase().trim()}::${String(row.draft_reply).slice(0, 40)}`;
        if (seenDraftKeys.has(dKey)) continue;
        seenDraftKeys.add(dKey);
        aiDrafts.push({
          id: `draft_${row.id}`,
          triage_id: row.id,
          lead_id: row.lead_id || null,
          channel: 'STRATO_EMAIL',
          sender_name: recipientName,
          sender_contact: recipientEmail,
          subject: draftSubject,
          original_subject: row.subject || '',
          body: row.draft_reply,
          is_inbound: false,
          is_draft: true,
          draft_source: 'AI',
          draft_status: row.draft_status || 'pending',
          category: row.category,
          intent: row.intent,
          ai_summary: row.reason || null,
          timestamp: row.email_date || row.created_at || new Date().toISOString(),
        });
      }

      const sortedAiDrafts = [...aiDrafts].sort(
        (a, b) => new Date(b.timestamp || 0) - new Date(a.timestamp || 0)
      );

      setConvertedMap(initialConvertedMap);
      setContacts(uniqueContacts);
      setDrafts(sortedAiDrafts);

      // Load live Strato Drafts asynchronously in background (never blocks initial render)
      api.getStratoDrafts().then(stratoDrafts => {
        if (!stratoDrafts || !stratoDrafts.length) return;
        const normalizedStratoDrafts = stratoDrafts.map(sd => ({
          ...sd,
          is_inbound: false,
          is_draft: true,
          draft_source: 'STRATO',
          channel: 'STRATO_EMAIL',
        }));
        setDrafts(prev => {
          const onlyAi = prev.filter(d => d.draft_source !== 'STRATO');
          return [...onlyAi, ...normalizedStratoDrafts].sort(
            (a, b) => new Date(b.timestamp || 0) - new Date(a.timestamp || 0)
          );
        });
      }).catch(() => {});
    } catch (err) {
      console.error('Error loading communications:', err);
      setContacts([]);
      setDrafts([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadCommunications();
  }, []);

  const selectContact = async (c) => {
    setSelected(c);
    if (c.is_draft) {
      setThread([c]);
      setThreadLoading(false);
      return;
    }
    setThreadLoading(true);
    try {
      const peerEmail = (c.sender_contact || '').toLowerCase().trim();
      const messages = c.lead_id
        ? await api.getCommunications({ lead_id: c.lead_id })
        : (peerEmail ? await api.getCommunications({ client_email: peerEmail }) : [c]);
      const sorted = [...(messages.length ? messages : [c])].sort((a, b) => new Date(a.timestamp) - new Date(b.timestamp));
      setThread(sorted);
    } catch {
      setThread([c]);
    } finally {
      setThreadLoading(false);
    }
  };

  const handleConvertToLead = async (msg) => {
    setConverting(true);
    try {
      await api.createLead({
        name: msg.sender_name || 'Inbound Lead',
        email: msg.sender_contact,
        channel: 'EMAIL',
        intent: msg.intent || 'BUY_INTENT',
        status: 'NEW',
        message: msg.body,
        notes: 'Converted from Communications Inbox'
      });
      setConvertedMap(prev => ({ ...prev, [msg.id]: true }));
      toast.success(`Successfully converted message from ${msg.sender_name || msg.sender_contact} into a Lead.`);
      loadCommunications();
    } catch (err) {
      console.error(err);
      toast.error('Error converting email to lead: ' + err.message);
    } finally {
      setConverting(false);
    }
  };

  const handleSyncEmails = async () => {
    setPollingEmail(true);
    try {
      const res = await api.triggerEmailPoll();
      const count = res.processed || 0;
      toast.success(`Strato Inbox Sync Complete: ${count} new email lead(s) processed.`);
      loadCommunications();
    } catch (err) {
      toast.error('Error syncing Strato email inbox: ' + err.message);
    } finally {
      setPollingEmail(false);
    }
  };

  // Every inbox mail is shown (nothing hidden as "spam"); the tag dropdown narrows the list.
  const nonSpamContacts = contacts;
  const inboundCount = contacts.filter(c => c.is_inbound !== false).length;
  const outboundCount = contacts.filter(c => c.is_inbound === false).length;
  const aiDraftCount = drafts.filter(d => d.draft_source !== 'STRATO').length;
  const stratoDraftCount = drafts.filter(d => d.draft_source === 'STRATO').length;
  const draftCount = drafts.length;
  const tagCounts = contacts.reduce((acc, c) => {
    if (c.tag) acc[c.tag] = (acc[c.tag] || 0) + 1;
    return acc;
  }, {});

  const baseList = directionFilter === 'DRAFT' ? drafts : contacts;

  const filtered = baseList
    .filter(c => {
      if (c.is_draft) {
        if (directionFilter !== 'DRAFT') return false;
        if (draftSourceFilter === 'AI') return c.draft_source !== 'STRATO';
        if (draftSourceFilter === 'STRATO') return c.draft_source === 'STRATO';
        return true;
      }
      if (directionFilter === 'INBOUND' && c.is_inbound === false) return false;
      if (directionFilter === 'OUTBOUND' && c.is_inbound !== false) return false;
      if (tagFilter !== 'ALL' && c.tag !== tagFilter) return false;
      if (filter === 'ALL') return true;
      if (filter === 'EMAIL') return c.channel === 'EMAIL' || c.channel === 'OUTLOOK_EMAIL' || c.channel === 'STRATO_EMAIL';
      if (filter === 'TELEGRAM') return c.channel === 'TELEGRAM';
      return c.channel === filter;
    })
    .filter(c => {
      if (!search) return true;
      const q = search.toLowerCase();
      const name = (cleanText(c.sender_name) || c.sender_contact || '').toLowerCase();
      const subj = (cleanText(c.subject) || '').toLowerCase();
      const body = (cleanText(c.body) || '').toLowerCase();
      return name.includes(q) || subj.includes(q) || body.includes(q);
    });

  const channelBadge = (ch) => {
    if (ch === 'TELEGRAM') return <span className="badge badge-info" style={{ fontSize: '0.65rem' }}>TG</span>;
    if (ch === 'EMAIL' || ch === 'OUTLOOK_EMAIL' || ch === 'STRATO_EMAIL') return <span className="badge badge-info" style={{ fontSize: '0.65rem' }}>Email</span>;
    return null;
  };

  const directionBadge = (c) => {
    if (c.is_draft) {
      const isStrato = c.draft_source === 'STRATO';
      return (
        <span
          className="badge"
          style={{
            fontSize: '0.62rem',
            padding: '1px 6px',
            background: isStrato ? 'rgba(99, 102, 241, 0.14)' : 'rgba(217, 144, 0, 0.14)',
            color: isStrato ? '#4f46e5' : '#b45309',
            fontWeight: 600,
          }}
        >
          {isStrato ? 'Strato Draft' : 'AI Draft'}
        </span>
      );
    }
    const isInbound = c.is_inbound !== false;
    return (
      <span
        className="badge"
        style={{
          fontSize: '0.62rem',
          padding: '1px 6px',
          background: isInbound ? 'rgba(16, 185, 129, 0.14)' : 'rgba(59, 130, 246, 0.14)',
          color: isInbound ? '#059669' : '#2563eb',
          fontWeight: 600,
        }}
      >
        {isInbound ? '↓ Received' : '↑ Sent'}
      </span>
    );
  };

  return (
    <div style={{ height: 'calc(100vh - 120px)', display: 'flex', flexDirection: 'column' }}>
      {/* Frappe Workspace Header */}
      <div className="page-header" style={{ marginBottom: 16 }}>
        <div className="page-header-left">
          <h1 className="page-title">Communications Inbox</h1>
          <p className="page-subtitle">Live unified inbox (Strato IMAP & Outlook) integration</p>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          {/* Channel Tabs */}
          {/* <div style={{ display: 'inline-flex', background: 'var(--border)', padding: 2, borderRadius: 'var(--radius-sm)' }}>
            {['EMAIL', 'TELEGRAM'].map(f => (
              <button key={f} onClick={() => {
                if (f === 'TELEGRAM') setShowTelegramModal(true);
                else setFilter(f);
              }} style={{
                padding: '5px 12px', borderRadius: 4, fontWeight: 600, fontSize: '0.75rem',
                border: 'none', cursor: 'pointer',
                background: filter === f ? 'var(--surface)' : 'transparent',
                color: filter === f ? 'var(--text-primary)' : 'var(--text-muted)',
                boxShadow: filter === f ? 'var(--shadow-xs)' : 'none',
              }}>{f === 'EMAIL' ? 'EMAIL' : f}</button>
            ))}
          </div> */}

          {/* Direction Filter Tabs: Received vs Sent vs Draft vs All */}
          {directionFilter !== null && (
            <div style={{ display: 'inline-flex', background: 'var(--border)', padding: 2, borderRadius: 'var(--radius-sm)' }}>
              {[
                { id: 'INBOUND', label: `↓ Received (${inboundCount})` },
                { id: 'OUTBOUND', label: `↑ Sent (${outboundCount})` },
                { id: 'DRAFT', label: `Draft (${draftCount})` },
                { id: 'ALL', label: `All (${inboundCount + outboundCount})` },
              ].map(tab => (
                <button
                  key={tab.id}
                  onClick={() => {
                    if (tab.id === 'DRAFT' || directionFilter === 'DRAFT') {
                      setSelected(null);
                      setThread([]);
                    }
                    setDirectionFilter(tab.id);
                  }}
                  style={{
                    padding: '5px 10px', borderRadius: 4, fontWeight: 600, fontSize: '0.73rem',
                    border: 'none', cursor: 'pointer',
                    background: directionFilter === tab.id ? 'var(--surface)' : 'transparent',
                    color: directionFilter === tab.id ? 'var(--text-primary)' : 'var(--text-muted)',
                    boxShadow: directionFilter === tab.id ? 'var(--shadow-xs)' : 'none',
                  }}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          )}

          <select
            className="input"
            value={tagFilter}
            onChange={e => setTagFilter(e.target.value)}
            style={{ fontSize: '0.75rem', padding: '5px 8px', minWidth: 150 }}
            title="Filter by mail tag"
          >
            <option value="ALL">All tags ({contacts.length})</option>
            {Object.keys(tagCounts).sort().map(t => (
              <option key={t} value={t}>{t} ({tagCounts[t]})</option>
            ))}
          </select>

          <button
            className="btn btn-secondary btn-sm"
            onClick={handleSyncEmails}
            disabled={pollingEmail}
          >
            <Mail size={13} />
            {pollingEmail ? 'Syncing…' : 'Sync Strato'}
          </button>

          <button className="btn btn-secondary btn-sm" onClick={loadCommunications}>
            <RefreshCw size={13} />
          </button>
        </div>
      </div>

      <div className={`split-panel ${selected ? 'thread-active' : ''}`} style={{ flex: 1, minHeight: 0 }}>
        {/* Contact list */}
        <div className="split-left">
          <div style={{ padding: '8px 12px', borderBottom: '1px solid var(--border)', position: 'sticky', top: 0, zIndex: 10, background: 'var(--surface)' }}>
            <div className="search-bar" style={{ maxWidth: '100%' }}>
              <Search size={13} />
              <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search messages & contacts…" />
            </div>
            {directionFilter === 'DRAFT' && (
              <div style={{ display: 'flex', gap: 6, marginTop: 8, flexWrap: 'wrap' }}>
                {[
                  { id: 'ALL', label: `All Drafts (${draftCount})` },
                  { id: 'AI', label: `AI Drafts (${aiDraftCount})` },
                  { id: 'STRATO', label: `Strato Drafts (${stratoDraftCount})` },
                ].map(opt => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setDraftSourceFilter(opt.id)}
                    style={{
                      padding: '3px 9px',
                      borderRadius: 999,
                      border: '1px solid var(--border)',
                      fontSize: '0.7rem',
                      fontWeight: 600,
                      cursor: 'pointer',
                      background: draftSourceFilter === opt.id ? 'var(--primary)' : 'var(--bg-subtle, transparent)',
                      color: draftSourceFilter === opt.id ? '#fff' : 'var(--text-muted)',
                    }}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            )}
          </div>

          {loading ? (
            <div className="loading-spinner"><div className="spinner" /></div>
          ) : filtered.length === 0 ? (
            <div className="empty-state">
              <MessageSquare size={24} />
              <h3>
                {showSpam
                  ? 'No filtered spam messages'
                  : directionFilter === 'DRAFT'
                    ? 'No AI-drafted replies'
                    : 'No messages found'}
              </h3>
              <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                {showSpam
                  ? 'Spam folder is clean.'
                  : directionFilter === 'DRAFT'
                    ? 'Replies drafted by AI will appear here.'
                    : 'Try selecting another filter or clear search.'}
              </p>
            </div>
          ) : (
            filtered.map(c => {
              const av = getAvatar(c);
              const isActive = selected?.id === c.id;
              const isInbound = !c.is_draft && c.is_inbound !== false;
              const displayName = c.is_draft
                ? `To: ${formatContactName(cleanText(c.sender_name) || c.sender_contact, c.sender_contact)}`
                : isInbound
                  ? (cleanText(c.sender_name) || c.sender_contact || 'Unknown')
                  : `To: ${(c.sender_contact || 'Client').split('@')[0]}`;
              const preview = cleanText(c.body).slice(0, 65) || cleanText(c.subject) || '—';
              return (
                <div key={c.id} className={`contact-item${isActive ? ' active' : ''}`} onClick={() => {
                  if (c.channel === 'TELEGRAM') setShowTelegramModal(true);
                  else selectContact(c);
                }}>
                  <div className={`contact-avatar ${av.cls}`}>{av.icon}</div>
                  <div className="contact-info">
                    <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginBottom: 2, flexWrap: 'wrap' }}>
                      <span className="contact-name">{displayName}</span>
                      {directionBadge(c)}
                      {c.tag && (
                        <span className="badge" style={{ fontSize: '0.62rem', padding: '1px 6px', background: 'rgba(100,116,139,0.14)', color: '#475569', fontWeight: 600 }}>
                          {c.tag}
                        </span>
                      )}
                      {channelBadge(c.channel)}
                    </div>
                    <div className="contact-preview">{preview}</div>
                  </div>
                  <div style={{ fontSize: '0.65rem', color: 'var(--text-muted)', flexShrink: 0 }}>{formatTs(c.timestamp)}</div>
                </div>
              );
            })
          )}
        </div>

        {/* Thread panel */}
        <div className="split-right">
          {!selected ? (
            <div className="empty-state" style={{ height: '100%', justifyContent: 'center' }}>
              <MessageSquare size={32} style={{ opacity: .2 }} />
              <h3>{!showSpam && directionFilter === 'DRAFT' ? 'Select an AI draft' : 'Select a conversation'}</h3>
              <p>
                {!showSpam && directionFilter === 'DRAFT'
                  ? 'Click an item on the left to view the email reply drafted by AI.'
                  : 'Click a message thread to view full details & convert to a CRM Lead.'}
              </p>
            </div>
          ) : (
            <>
              <div className="thread-header">
                <button className="btn-icon show-on-mobile" style={{ padding: 4, flexShrink: 0 }} onClick={() => setSelected(null)}>
                  <ChevronLeft size={18} />
                </button>
                <div className="thread-header-peer">
                  <div className={`contact-avatar ${getAvatar(selected).cls}`} style={{ fontSize: '0.7rem' }}>
                    {getAvatar(selected).icon}
                  </div>
                  <div className="thread-header-info">
                    <div className="thread-header-name">
                      {formatContactName(
                        selected.is_draft
                          ? (cleanText(selected.sender_name) || selected.sender_contact)
                          : (selected.is_inbound === false ? selected.sender_contact : (cleanText(selected.sender_name) || selected.sender_contact)),
                        selected.sender_contact
                      )}
                    </div>
                    <div className="thread-header-email">{selected.sender_contact}</div>
                  </div>
                </div>

                <div className="thread-header-actions">
                  {selected.is_draft ? (
                    <span className="thread-count-pill">AI Draft · Read-Only</span>
                  ) : (
                    <>
                      {thread.length > 0 && selected.channel !== 'TELEGRAM' && (
                        <span className="thread-count-pill">
                          {thread.length} {thread.length === 1 ? 'message' : 'messages'}
                        </span>
                      )}
                      <button
                        className={`btn ${convertedMap[selected.id] ? 'btn-secondary' : 'btn-primary'} btn-sm`}
                        onClick={() => handleConvertToLead(selected)}
                        disabled={converting || convertedMap[selected.id]}
                      >
                        {convertedMap[selected.id] ? <CheckCircle2 size={13} /> : <UserPlus size={13} />}
                        <span>{convertedMap[selected.id] ? 'Converted to Lead' : 'Convert to Lead'}</span>
                      </button>
                    </>
                  )}
                </div>
              </div>

              <div style={{ flex: 1, overflowY: 'auto' }}>
                {threadLoading ? (
                  <div className="loading-spinner"><div className="spinner" /></div>
                ) : selected.channel === 'TELEGRAM' ? (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', gap: 16 }}>
                    <div style={{ width: 64, height: 64, borderRadius: '50%', background: '#0088cc', color: 'white', display: 'flex', alignItems: 'center', justifyContent: 'center', boxShadow: '0 4px 12px rgba(0, 136, 204, 0.3)' }}>
                      <Send size={32} />
                    </div>
                    <div style={{ textAlign: 'center' }}>
                      <h3 style={{ margin: 0, fontSize: '1.2rem', color: 'var(--text-primary)' }}>Telegram Chatbot</h3>
                      <p style={{ margin: '8px 0 0 0', fontSize: '0.85rem', color: 'var(--text-muted)' }}>Continue this conversation in our dedicated Telegram Bot.</p>
                    </div>
                    <a
                      href="https://t.me/car_agents_bot"
                      target="_blank"
                      rel="noreferrer"
                      className="btn btn-primary"
                      style={{ marginTop: 12, padding: '10px 24px', fontSize: '0.9rem' }}
                    >
                      Open in Telegram <ExternalLink size={14} style={{ marginLeft: 6 }} />
                    </a>
                  </div>
                ) : (
                  // ── Email Thread — Frappe Email Communication View ──
                  <div className="email-thread-bg">
                    {thread.map(msg => (
                      <EmailViewCard
                        key={msg.id}
                        msg={msg}
                        toAddress="info@car-agents.de"
                      />
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>

      {/* Telegram Redirect Modal */}
      {showTelegramModal && (
        <div className="modal-overlay" onClick={() => setShowTelegramModal(false)}>
          <div className="modal" onClick={e => e.stopPropagation()} style={{ maxWidth: 400, padding: 32, textAlign: 'center' }}>
            <div style={{ position: 'relative' }}>
              <button className="btn-icon" onClick={() => setShowTelegramModal(false)} style={{ position: 'absolute', right: -16, top: -16 }}>
                <X size={18} />
              </button>
              <div style={{ width: 72, height: 72, borderRadius: '50%', background: '#0088cc', color: 'white', display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto 20px', boxShadow: '0 4px 12px rgba(0, 136, 204, 0.3)' }}>
                <Send size={36} />
              </div>
              <h3 style={{ margin: 0, fontSize: '1.25rem', color: 'var(--text-primary)' }}>Telegram Chatbot</h3>
              <p style={{ margin: '12px 0 24px', fontSize: '0.9rem', color: 'var(--text-muted)' }}>Go to our dedicated Telegram Bot to manage these communications and messages.</p>
              <a
                href="https://t.me/car_agents_bot"
                target="_blank"
                rel="noreferrer"
                className="btn btn-primary"
                style={{ width: '100%', justifyContent: 'center', padding: '12px 0', fontSize: '0.95rem' }}
                onClick={() => setShowTelegramModal(false)}
              >
                Open in Telegram <ExternalLink size={16} style={{ marginLeft: 8 }} />
              </a>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}