import { useState, useEffect, useMemo } from 'react';
import {
  X, Mail, Phone, Car, User, Tag, Clock, ArrowRight, Loader2, Sparkles,
  CheckCircle, AlertCircle, Copy, Check, MessageCircle, ChevronDown, ChevronUp
} from 'lucide-react';
import { api } from '../api/api';
import EmailViewCard from './EmailViewCard';
import { formatDistanceToNow, format } from 'date-fns';
import { cleanText, formatContactName, getCleanInitials } from '../utils/textUtils';

function timeAgo(iso) {
  try { return formatDistanceToNow(new Date(iso), { addSuffix: true }); } catch { return '—'; }
}

function formatWhatsAppStamp(iso) {
  try { return format(new Date(iso), 'h:mm a, dd/MM/yyyy').toLowerCase(); } catch { return ''; }
}

function normalizeDigits(val) {
  return String(val || '').replace(/\D/g, '');
}

// ─── Deterministic Mirror of whatsapp_flow.py (reconstructs bot replies & flow closures for legacy inbound-only logs) ──

const FLOW_OPTIONS = {
  intent: [
    ['sell', 'Fahrzeug verkaufen', 'Sell a vehicle'],
    ['buy', 'Fahrzeug suchen', 'Source / buy a vehicle'],
    ['sell_and_source', 'Verkauf & Suche', 'Sell & source'],
    ['advertised', 'Inseriertes Fahrzeug', 'Advertised vehicle'],
    ['other', 'Andere Frage', 'Other question'],
  ],
  sell_timeframe: [
    ['quick', 'Sofort / diese Woche', 'Immediately / this week'],
    ['month', 'Binnen 1 Monat', 'Within 1 month'],
    ['quarter', '1-3 Monate', '1-3 months'],
    ['valuation', 'Nur Orientierung', 'Just exploring'],
  ],
  buy_timeframe: [
    ['week', 'Sofort / diese Woche', 'Immediately / this week'],
    ['month', 'Binnen 1 Monat', 'Within 1 month'],
    ['quarter', '1-3 Monate', '1-3 months'],
    ['looking', 'Nur informieren', 'Just looking'],
  ],
};

const FLOW_TEXT = {
  de: {
    consent: 'Mit Ihrer Antwort stimmen Sie zu, dass wir Ihre Angaben speichern, um Sie zu kontaktieren.',
    welcome: 'Hallo! Hier ist CAR-AGENTS. Vielen Dank fuer Ihre Nachricht.',
    intent: 'Wie koennen wir Ihnen weiterhelfen?',
    sell_vehicle: 'Welches Fahrzeug moechten Sie verkaufen? (Marke, Modell, Baujahr / Erstzulassung) - oder senden Sie direkt ein Foto des Fahrzeugscheins.',
    sell_timeframe: 'In welchem Zeitraum moechten Sie das Fahrzeug verkaufen?',
    sell_location: 'Wo befindet sich das Fahrzeug aktuell? (PLZ oder Stadt)',
    buy_vehicle: 'Welches Fahrzeug oder welchen Fahrzeugtyp suchen Sie, und wofuer moechten Sie es nutzen? (Marke/Modell, Einsatzzweck & wichtige Wuensche)',
    buy_timeframe: 'In welchem Zeitraum moechten Sie das Fahrzeug kaufen?',
    buy_location: 'In welcher Region bzw. Stadt befinden Sie sich?',
    adv_details: 'Vielen Dank fuer Ihr Interesse an einem inserierten Fahrzeug! Um welches Fahrzeug geht es genau, und wie koennen wir helfen (Verfuegbarkeit, Besichtigung, Preisangebot oder Rueckruf inkl. passender Uhrzeit)?',
    comb_vehicles: 'Gerne helfen wir bei Verkauf und Neuanschaffung! Welches Fahrzeug moechten Sie verkaufen (Marke, Modell, Baujahr) und welches Fahrzeug suchen Sie als Ersatz?',
    comb_timing: 'Wie haengen Verkauf und Neuanschaffung zeitlich zusammen, und wie/wann erreichen wir Sie am besten fuer ein kurzes persoenliches Gespraech?',
    callback: 'Wie und zu welchen Zeiten erreichen wir Sie am besten fuer ein kurzes persoenliches Gespraech? (z. B. Anruf oder WhatsApp, Uhrzeit)',
    retry: 'Bitte waehlen Sie eine der Optionen unten aus.',
    done_HOT: 'Vielen Dank! Wir melden uns sehr zeitnah persoenlich bei Ihnen.',
    done_WARM: 'Vielen Dank! Wir melden uns in Kuerze persoenlich bei Ihnen.',
    done_COLD: 'Vielen Dank fuer Ihr Interesse! Schreiben Sie uns jederzeit, wenn wir helfen koennen.',
  },
  en: {
    consent: 'By replying you agree that we store your details to contact you.',
    welcome: 'Hello! This is CAR-AGENTS. Thank you for your message.',
    intent: 'How can we help you today?',
    sell_vehicle: 'Which vehicle would you like to sell? (Make, model, year / first registration) - or simply send a photo of the registration papers.',
    sell_timeframe: 'What is your desired timeframe for selling the vehicle?',
    sell_location: 'Where is the vehicle currently located? (Postal code or city)',
    buy_vehicle: 'Which make/model or vehicle type are you looking for, and what is its intended use / key requirements?',
    buy_timeframe: 'What is your desired purchase timeframe?',
    buy_location: 'What is your location or preferred search region?',
    adv_details: 'Thank you for your interest in an advertised vehicle! Which listing are you referring to, and how can we help (availability, viewing time, price offer, or preferred callback time)?',
    comb_vehicles: 'We would be glad to help with both selling and sourcing! Which vehicle are you selling (make, model, year) and what replacement vehicle are you looking for?',
    comb_timing: 'How are the sale and replacement timed together, and what is the best channel & time to reach you personally?',
    callback: 'What is your preferred communication channel and suitable time for a quick personal conversation? (e.g., Call or WhatsApp, time window)',
    retry: 'Please choose one of the options below.',
    done_HOT: 'Thank you! We will personally get back to you very soon.',
    done_WARM: 'Thank you! We will get back to you personally shortly.',
    done_COLD: 'Thank you for your interest! Message us any time if we can help.',
  },
};

const EN_HINTS = new Set(['the', 'i', 'want', 'buy', 'sell', 'looking', 'car', 'my', 'you', 'hello', 'hi', 'please', 'interested', 'is', 'are', 'vehicle', 'listing']);
const BUY_RE = /\b(kaufen|kaufe|kauf|suche|suchen|beschaffung|buy|buying|looking for|source|sourcing)\b/i;
const SELL_RE = /\b(verkaufen|verkaufe|verkauf|ankauf|abgeben|sell|selling|valuation|bewertung|inzahlung|inzahlungnahme)\b/i;
const ADV_RE = /(inserat|inseriert|noch da|noch verfuegbar|noch verfügbar|besichtigung|probefahrt|reservier|mobile\.de|autoscout|kleinanzeigen|still available|test drive|viewing|advertised)/i;

function simDetectLang(text) {
  const low = String(text || '').toLowerCase();
  if (/[äöüß]/.test(low)) return 'de';
  const words = new Set(low.match(/[a-z]+/g) || []);
  let hits = 0;
  for (const w of words) if (EN_HINTS.has(w)) hits++;
  return hits >= 2 ? 'en' : 'de';
}

function simDetectIntent(text) {
  const low = String(text || '').toLowerCase();
  const sell = SELL_RE.test(low);
  const buy = BUY_RE.test(low);
  const adv = ADV_RE.test(low);
  if (sell && buy) return 'SELL_AND_SOURCE';
  if (adv && !sell) return 'ADVERTISED_BUYER';
  if (sell && !buy) return 'SELL';
  if (buy && !sell) return 'BUY';
  return null;
}

function simNewState(firstText) {
  const intent = simDetectIntent(firstText);
  let step = 'intent';
  if (intent === 'SELL') step = 'sell_vehicle';
  else if (intent === 'BUY') step = 'buy_vehicle';
  else if (intent === 'SELL_AND_SOURCE') step = 'comb_vehicles';
  else if (intent === 'ADVERTISED_BUYER') step = 'adv_details';
  return { lang: simDetectLang(firstText), intent, step, answers: {}, done: false, label: null };
}

function simScore(st) {
  const { intent, answers: a } = st;
  if (intent === 'ADVERTISED_BUYER' || intent === 'SELL_AND_SOURCE') return 'HOT';
  if (intent === 'BUY') return a.buy_timeframe === 'week' ? 'HOT' : (['month', 'quarter'].includes(a.buy_timeframe) ? 'WARM' : 'COLD');
  if (intent === 'SELL') return a.sell_timeframe === 'quick' ? 'HOT' : (['month', 'quarter'].includes(a.sell_timeframe) ? 'WARM' : 'COLD');
  return 'COLD';
}

function simSummary(st) {
  const { answers: a, intent } = st;
  const label = st.label || simScore(st);
  const icon = label === 'HOT' ? '🔥' : label === 'WARM' ? '🟡' : '❄️';
  const parts = [`${icon} ${label}`, intent || 'UNKNOWN'];
  const optEn = (step, id) => (FLOW_OPTIONS[step] || []).find(o => o[0] === id)?.[2];
  if (intent === 'BUY') {
    if (a.vehicle) parts.push(`Vehicle: ${a.vehicle}`);
    if (optEn('buy_timeframe', a.buy_timeframe)) parts.push(optEn('buy_timeframe', a.buy_timeframe));
    if (a.location) parts.push(`Loc: ${a.location}`);
    if (a.callback_availability) parts.push(`Callback: ${a.callback_availability}`);
  } else if (intent === 'SELL') {
    if (a.vehicle) parts.push(`Vehicle: ${a.vehicle}`);
    if (optEn('sell_timeframe', a.sell_timeframe)) parts.push(optEn('sell_timeframe', a.sell_timeframe));
    if (a.location) parts.push(`Loc: ${a.location}`);
    if (a.callback_availability) parts.push(`Callback: ${a.callback_availability}`);
  } else if (intent === 'ADVERTISED_BUYER' && a.advertised_inquiry) {
    parts.push(`Listing: ${a.advertised_inquiry}`);
  } else if (intent === 'SELL_AND_SOURCE') {
    if (a.combined_vehicles) parts.push(`Vehicles: ${a.combined_vehicles}`);
    if (a.timing_and_callback) parts.push(`Timing: ${a.timing_and_callback}`);
  }
  return parts.join(' | ');
}

function simFormatPrompt(st, firstContact = false) {
  const t = FLOW_TEXT[st.lang] || FLOW_TEXT.de;
  if (st.step === 'done') return t[`done_${st.label || 'COLD'}`];
  let body = t[st.step] || '';
  if (firstContact) body = `${t.welcome}\n\n${body}\n\n${t.consent}`;
  const opts = FLOW_OPTIONS[st.step];
  if (opts) {
    const lines = opts.map((o, i) => `${i + 1}. ${st.lang === 'de' ? o[1] : o[2]}`).join('\n');
    body = `${body}\n\n${lines}\n\n(Reply with 1-${opts.length})`;
  }
  return body;
}

function simStepInput(st, rawText) {
  const text = String(rawText || '').trim();
  const t = FLOW_TEXT[st.lang] || FLOW_TEXT.de;
  const freeMap = {
    sell_vehicle: 'vehicle',
    sell_location: 'location',
    buy_vehicle: 'vehicle',
    buy_location: 'location',
    adv_details: 'advertised_inquiry',
    comb_vehicles: 'combined_vehicles',
    comb_timing: 'timing_and_callback',
    callback: 'callback_availability',
  };
  if (freeMap[st.step]) {
    st.answers[freeMap[st.step]] = text;
  } else {
    const opts = FLOW_OPTIONS[st.step] || [];
    const low = text.toLowerCase();
    let choice = null;
    if (/^\d+$/.test(low) && Number(low) >= 1 && Number(low) <= opts.length) {
      choice = opts[Number(low) - 1][0];
    } else {
      const found = opts.find(o => low === o[0] || low === o[1].toLowerCase() || low === o[2].toLowerCase());
      if (found) choice = found[0];
    }
    if (!choice) {
      return `${t.retry}\n\n${simFormatPrompt(st, false)}`;
    }
    st.answers[st.step === 'intent' ? 'intent' : st.step] = choice;
  }

  // Advance state
  const finish = () => { st.step = 'done'; st.done = true; st.label = simScore(st); };
  if (st.step === 'intent') {
    const c = st.answers.intent;
    if (c === 'sell') { st.intent = 'SELL'; st.step = 'sell_vehicle'; }
    else if (c === 'buy') { st.intent = 'BUY'; st.step = 'buy_vehicle'; }
    else if (c === 'sell_and_source') { st.intent = 'SELL_AND_SOURCE'; st.step = 'comb_vehicles'; }
    else if (c === 'advertised') { st.intent = 'ADVERTISED_BUYER'; st.step = 'adv_details'; }
    else { st.intent = 'OTHER'; finish(); }
  } else if (st.step === 'sell_vehicle') st.step = 'sell_timeframe';
  else if (st.step === 'sell_timeframe') { if (st.answers.sell_timeframe === 'valuation') finish(); else st.step = 'sell_location'; }
  else if (st.step === 'sell_location') st.step = 'callback';
  else if (st.step === 'buy_vehicle') st.step = 'buy_timeframe';
  else if (st.step === 'buy_timeframe') { if (st.answers.buy_timeframe === 'looking') finish(); else st.step = 'buy_location'; }
  else if (st.step === 'buy_location') st.step = 'callback';
  else if (st.step === 'adv_details') finish();
  else if (st.step === 'comb_vehicles') st.step = 'comb_timing';
  else if (st.step === 'comb_timing') finish();
  else if (st.step === 'callback') finish();

  return simFormatPrompt(st, false);
}

/**
 * Group WhatsApp messages into 1 Card per Completed Lead Qualification Flow:
 * - Each flow contains BOTH customer messages AND bot replies (to-and-fro).
 * - For historical inbound-only logs (recorded before outbound bot logging was enabled),
 *   automatically reconstructs the exact CAR-AGENTS bot replies and closes each card
 *   as soon as that qualification completes!
 * - Returns flows ordered NEWEST FIRST (index 0 = Latest Flow; index 1..N = Older saved flows).
 */
function buildWhatsAppFlows(whatsappMsgs, leadName = 'Customer', leadPhone = '') {
  if (!whatsappMsgs || whatsappMsgs.length === 0) return [];

  const sorted = [...whatsappMsgs]
    .filter(m => m.subject !== 'Founder Voice Meeting Scheduled')
    .sort((a, b) => new Date(a.timestamp || a.created_at || 0).getTime() - new Date(b.timestamp || b.created_at || 0).getTime());

  const flows = [];
  let current = { messages: [], summaryText: null, closed: false };
  let simState = null;

  const closeAndPush = () => {
    if (current.messages.length > 0) {
      const firstTs = current.messages[0]?.timestamp || current.messages[0]?.created_at;
      const lastTs =
        current.messages[current.messages.length - 1]?.timestamp ||
        current.messages[current.messages.length - 1]?.created_at ||
        firstTs;
      flows.push({
        messages: current.messages,
        summaryText: current.summaryText,
        startedAt: firstTs,
        updatedAt: lastTs,
      });
    }
    current = { messages: [], summaryText: null, closed: false };
    simState = null;
  };

  for (let i = 0; i < sorted.length; i++) {
    const msg = sorted[i];
    const subj = String(msg.subject || '');
    const body = String(msg.body || '');
    const ts = msg.timestamp || msg.created_at;
    const msgTime = new Date(ts || 0).getTime();

    // Explicit `reset` marker -> close current card immediately
    if (subj === 'WhatsApp Session Reset') {
      closeAndPush();
      continue;
    }

    // Stored qualification completion summary -> attach to closing bot message & close this card!
    if (subj === 'WhatsApp Qualification Completed') {
      current.summaryText = body;
      // Merge summary onto the closing bot reply bubble so it reads just like WhatsApp chat, then close card
      const lastMsg = current.messages[current.messages.length - 1];
      if (lastMsg && !lastMsg.is_inbound && !String(lastMsg.body || '').includes(body)) {
        const contactBlock = leadName ? `\n👤 ${leadName}${leadPhone ? `\n📞 +${normalizeDigits(leadPhone)}` : ''}` : '';
        lastMsg.body = `${body}${contactBlock}\n\n${lastMsg.body}`;
      }
      closeAndPush();
      continue;
    }

    const prevMsg = current.messages[current.messages.length - 1];
    const prevTime = prevMsg ? new Date(prevMsg.timestamp || prevMsg.created_at || 0).getTime() : 0;
    const gapOver30Min = prevTime > 0 && msgTime - prevTime > 30 * 60 * 1000;
    const isExplicitNewFlow = subj === 'Inbound WhatsApp Message (New Flow)';

    if (current.messages.length > 0 && (isExplicitNewFlow || gapOver30Min)) {
      closeAndPush();
    }

    current.messages.push({ ...msg });

    // Check if the database already stored an outbound bot reply right after this inbound message
    const nextMsg = sorted[i + 1];
    const hasRealBotReplyNext =
      nextMsg &&
      !nextMsg.is_inbound &&
      nextMsg.subject !== 'WhatsApp Session Reset' &&
      nextMsg.subject !== 'WhatsApp Qualification Completed';

    if (msg.is_inbound && !hasRealBotReplyNext) {
      // Reconstruct the exact deterministic CAR-AGENTS Bot reply for historical inbound-only turns
      let botText = '';
      if (!simState) {
        simState = simNewState(body);
        botText = simFormatPrompt(simState, true);
      } else {
        botText = simStepInput(simState, body);
      }

      if (simState.done) {
        const summ = simSummary(simState);
        current.summaryText = summ;
        const contactBlock = leadName ? `\n👤 ${leadName}${leadPhone ? `\n📞 +${normalizeDigits(leadPhone)}` : ''}` : '';
        botText = `${summ}${contactBlock}\n\n${botText}`;
      }

      current.messages.push({
        id: `sim-${msg.id || i}`,
        channel: 'WHATSAPP',
        sender_name: 'CAR-AGENTS Bot',
        body: botText,
        is_inbound: false,
        timestamp: ts,
      });

      // Close card immediately once the lead finishes qualifying!
      if (simState.done) {
        closeAndPush();
      }
    } else if (!msg.is_inbound) {
      // Real stored bot reply: reset simulator state; also close card if this is a final thank-you closing reply
      simState = null;
      if (/(Vielen Dank! Wir melden uns|Thank you! We will (personally )?get back to you|Vielen Dank fuer Ihr Interesse|Thank you for your interest!)/i.test(body)) {
        // Wait if next row is 'WhatsApp Qualification Completed' so it attaches summary before closing
        if (!(nextMsg && nextMsg.subject === 'WhatsApp Qualification Completed')) {
          closeAndPush();
        }
      }
    }
  }

  closeAndPush();
  return flows.reverse(); // Latest card at index 0, older cards below!
}

function extractFlowMeta(summaryText, messages) {
  const txt = String(summaryText || '');
  let badge = null;
  if (/\bHOT\b/i.test(txt)) badge = { label: '🔥 HOT', className: 'badge-red' };
  else if (/\bWARM\b/i.test(txt)) badge = { label: '🟡 WARM', className: 'badge-amber' };
  else if (/\bCOLD\b/i.test(txt)) badge = { label: '❄️ COLD', className: 'badge-gray' };

  let intentTag = null;
  if (/\bSELL_AND_SOURCE\b/i.test(txt)) intentTag = 'SELL & SOURCE';
  else if (/\bADVERTISED_BUYER\b/i.test(txt)) intentTag = 'ADVERTISED VEHICLE';
  else if (/\bSELL\b/i.test(txt)) intentTag = 'SELL';
  else if (/\bBUY\b/i.test(txt)) intentTag = 'BUY / SOURCE';

  const firstInbound = (messages || []).find(m => m.is_inbound)?.body || '';
  return { badge, intentTag, preview: firstInbound.slice(0, 48) };
}

function WhatsAppFlowCard({ flow, flowNumber, isLatest, defaultExpanded = true, customerName }) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const { badge, intentTag } = extractFlowMeta(flow.summaryText, flow.messages);

  const cardTitle = isLatest ? `Lead Flow #${flowNumber} (Latest)` : `Lead Flow #${flowNumber}`;

  return (
    <div style={{
      border: isLatest ? '1.5px solid rgba(22, 163, 74, 0.45)' : '1px solid var(--border)',
      borderRadius: 'var(--radius)',
      background: 'var(--bg-surface)',
      overflow: 'hidden',
      boxShadow: 'var(--shadow-xs)',
    }}>
      {/* Card Header */}
      <button
        type="button"
        onClick={() => setExpanded(v => !v)}
        style={{
          width: '100%',
          padding: '11px 14px',
          background: isLatest ? 'rgba(22, 163, 74, 0.06)' : 'var(--bg-surface-subtle)',
          border: 'none',
          borderBottom: expanded ? '1px solid var(--border)' : 'none',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 10,
          cursor: 'pointer',
          textAlign: 'left',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 7, minWidth: 0, flexWrap: 'wrap' }}>
          <img src="/assets/whatsapp.png" alt="WhatsApp" style={{ width: 14, height: 14, objectFit: 'contain', flexShrink: 0 }} />
          <span style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-primary)' }}>
            {cardTitle}
          </span>
          {intentTag && (
            <span className="badge badge-blue" style={{ fontSize: '0.64rem', fontWeight: 600 }}>
              {intentTag}
            </span>
          )}
          {badge && (
            <span className={`badge ${badge.className}`} style={{ fontSize: '0.65rem', fontWeight: 600 }}>
              {badge.label}
            </span>
          )}
          <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
            · {formatWhatsAppStamp(flow.startedAt)}
          </span>
        </div>

        <div style={{ color: 'var(--text-muted)', display: 'flex', alignItems: 'center', flexShrink: 0 }}>
          {expanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
        </div>
      </button>

      {/* Full To-and-Fro Transcript Inside This Card */}
      {expanded && (
        <div style={{
          padding: '12px 14px',
          background: 'var(--bg-canvas)',
          display: 'flex',
          flexDirection: 'column',
          gap: 10,
        }}>
          {flow.messages.map((m, idx) => {
            const inbound = Boolean(m.is_inbound);
            const speaker = inbound ? (m.sender_name || customerName || 'Customer') : 'CAR-AGENTS Bot';
            const stamp = formatWhatsAppStamp(m.timestamp || m.created_at);

            return (
              <div
                key={m.id || idx}
                style={{
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: inbound ? 'flex-start' : 'flex-end',
                }}
              >
                <div style={{
                  maxWidth: '90%',
                  padding: '9px 12px',
                  borderRadius: inbound ? '12px 12px 12px 3px' : '12px 12px 3px 12px',
                  background: inbound ? 'var(--bg-surface)' : 'rgba(22, 163, 74, 0.09)',
                  border: inbound ? '1px solid var(--border)' : '1px solid rgba(22, 163, 74, 0.28)',
                  boxShadow: 'var(--shadow-xs)',
                }}>
                  <div style={{
                    fontSize: '0.69rem',
                    fontWeight: 600,
                    marginBottom: 4,
                    color: inbound ? 'var(--primary)' : 'var(--status-green-text, #15803d)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 10,
                  }}>
                    <span>{speaker}</span>
                    <span style={{ fontWeight: 400, color: 'var(--text-muted)', fontSize: '0.66rem' }}>
                      [{stamp}]
                    </span>
                  </div>
                  <div style={{
                    fontSize: '0.8rem',
                    lineHeight: 1.48,
                    color: 'var(--text-primary)',
                    whiteSpace: 'pre-wrap',
                    wordBreak: 'break-word',
                  }}>
                    {m.body || '—'}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

function Field({ label, value, fullWidth, isCode, hint }) {
  return (
    <div className={`crm-field${fullWidth ? ' full-width' : ''}`}
         style={fullWidth ? { gridColumn: '1 / -1' } : {}}>
      <div className="crm-field-label">{label}</div>
      <div className={`crm-field-value${!value ? ' muted' : ''}${isCode ? ' code-text' : ''}`}>
        {value || '—'}
      </div>
      {hint && <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: 2 }}>{hint}</div>}
    </div>
  );
}

/**
 * LeadDetailPanel — High-density, executive Frappe CRM detail panel.
 */
export default function LeadDetailPanel({ lead, onClose, onConvert, onRefresh, converting, onEdit }) {
  const [activeTab, setActiveTab] = useState('overview');
  const [comms, setComms] = useState([]);
  const [commsLoading, setCommsLoading] = useState(false);
  const [copiedField, setCopiedField] = useState(null);

  const displayName = lead ? formatContactName(lead.name, lead.email, lead.vehicle_interest || lead.model) : 'Customer';

  // Load all communications (WhatsApp + Email) as soon as the panel opens
  useEffect(() => {
    if (!lead?.id) return;
    let cancelled = false;
    setCommsLoading(true);

    const leadPhoneTail = normalizeDigits(lead.phone).slice(-8);
    const leadEmailLow = (lead.email || '').toLowerCase().trim();

    api.getCommunications({ lead_id: lead.id })
      .then(async (byId) => {
        if (byId && byId.length > 0) return byId;
        const all = await api.getCommunications();
        return (all || []).filter(c => {
          if (c.lead_id && String(c.lead_id) === String(lead.id)) return true;
          if (leadEmailLow && (c.sender_contact || '').toLowerCase() === leadEmailLow) return true;
          const cTail = normalizeDigits(c.sender_contact).slice(-8);
          return Boolean(leadPhoneTail && cTail && cTail === leadPhoneTail);
        });
      })
      .then(rows => {
        if (!cancelled) setComms(rows || []);
      })
      .catch(() => {
        if (!cancelled) setComms([]);
      })
      .finally(() => {
        if (!cancelled) setCommsLoading(false);
      });

    return () => { cancelled = true; };
  }, [lead?.id, lead?.phone, lead?.email, lead?.updated_at, lead?.founder_alerted_at]);

  const { whatsappFlows, emails } = useMemo(() => {
    const waMsgs = [];
    const emailMsgs = [];
    for (const c of (comms || [])) {
      const ch = String(c.channel || '').toUpperCase();
      if (ch.includes('WHATSAPP')) waMsgs.push(c);
      else emailMsgs.push(c);
    }
    emailMsgs.sort((a, b) => new Date(b.timestamp || 0).getTime() - new Date(a.timestamp || 0).getTime());
    return {
      whatsappFlows: buildWhatsAppFlows(waMsgs, displayName, lead?.phone || ''),
      emails: emailMsgs,
    };
  }, [comms, displayName, lead?.phone]);

  if (!lead) return null;

  const isCombined = /SELL_AND_SOURCE|Combined vehicle sale/i.test(`${lead.notes || ''} ${lead.label_reason || ''}`);
  const isSell = (lead.intent || '').toUpperCase().includes('SELL');
  const intentLabel = isCombined ? 'Sell + Buy (§6)' : (isSell ? 'Sell Side' : 'Buy Side');
  const isSpam = lead.status === 'SPAM';
  const isMobileRelay = /-mo-mo@kontakt\.mobile\.de/i.test(lead.email || '');

  const initials = getCleanInitials(lead.name || lead.email);
  const latestActivityTs = lead.founder_alerted_at || lead.updated_at || lead.created_at;

  // Label configuration
  const labelKey = (lead.label || lead.lead_label || '').toLowerCase();
  const labelConfig = labelKey === 'hot'
    ? { icon: AlertCircle, badgeClass: 'badge-red', text: 'Hot Lead', color: 'var(--status-red-text)' }
    : labelKey === 'warm'
      ? { icon: Clock, badgeClass: 'badge-amber', text: 'Warm Lead', color: 'var(--status-amber-text)' }
      : labelKey === 'cold'
        ? { icon: CheckCircle, badgeClass: 'badge-gray', text: 'Cold Lead', color: 'var(--text-muted)' }
        : null;

  // Source configuration
  const srcRaw = (lead.source || lead.channel || 'MANUAL').toUpperCase();
  const isWhatsApp = srcRaw.includes('WHATSAPP');
  const isEmail = srcRaw.includes('EMAIL') || srcRaw.includes('STRATO');

  const copyToClipboard = (text, fieldName) => {
    if (!text) return;
    navigator.clipboard.writeText(text);
    setCopiedField(fieldName);
    setTimeout(() => setCopiedField(null), 1800);
  };

  return (
    <>
      <div className="panel-backdrop" onClick={onClose} />

      <aside className="crm-detail-panel">
        {/* ── Top Header ── */}
        <div className="crm-panel-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 14, minWidth: 0, flex: 1 }}>
            <div className={`crm-header-avatar ${isSpam ? 'spam' : isSell ? 'sell' : 'buy'}`}>
              {initials}
            </div>

            <div style={{ flex: 1, minWidth: 0 }}>
              <div className="crm-header-title" title={displayName}>
                {displayName}
              </div>
              <div className="crm-header-meta-row">
                <span className={`crm-tag ${isSell ? 'crm-tag-green' : 'crm-tag-purple'}`}>
                  {intentLabel}
                </span>

                {labelConfig && (
                  <span className={`crm-tag ${labelKey === 'hot' ? 'crm-tag-red' : labelKey === 'warm' ? 'crm-tag-amber' : 'crm-tag-slate'}`}>
                    <labelConfig.icon size={11} />
                    {labelConfig.text}
                  </span>
                )}

                {isWhatsApp && (
                  <span className="crm-tag crm-tag-green">
                    <img src="/assets/whatsapp.png" alt="WhatsApp" style={{ width: 12, height: 12, objectFit: 'contain' }} />
                    WhatsApp
                  </span>
                )}

                {isEmail && (
                  <span className="crm-tag crm-tag-slate">
                    <Mail size={11} /> Email
                  </span>
                )}

                {isMobileRelay && (
                  <span className="crm-tag crm-tag-slate" style={{ fontSize: '0.68rem' }} title="Anonymized proxy relay from mobile.de">
                    mobile.de Relay
                  </span>
                )}
              </div>
            </div>
          </div>

          <button className="crm-close-btn" onClick={onClose} title="Close Panel">
            <X size={16} />
          </button>
        </div>

        {/* ── Tabs Navigation ── */}
        <div className="crm-detail-tabs">
          {[
            { key: 'overview', label: 'Overview' },
            {
              key: 'chat',
              label: 'Chat Flows',
              badge: whatsappFlows.length ? `${whatsappFlows.length}` : null
            },
            {
              key: 'qualification',
              label: 'Qualification',
              badge: lead.qualification_answers?.length ? `${lead.qualification_answers.length}` : null
            },
            {
              key: 'activity',
              label: 'Activity',
              badge: emails.length ? `${emails.length}` : null
            },
          ].map(t => (
            <button
              key={t.key}
              className={`crm-detail-tab ${activeTab === t.key ? 'active' : ''}`}
              onClick={() => setActiveTab(t.key)}
            >
              {t.label}
              {t.badge && (
                <span className="badge badge-gray" style={{ fontSize: '0.65rem', padding: '0 5px', minWidth: 16, marginLeft: 5 }}>
                  {t.badge}
                </span>
              )}
            </button>
          ))}
        </div>

        {/* ── Scrollable Body ── */}
        <div className="crm-detail-body">

          {/* ───── OVERVIEW TAB ───── */}
          {activeTab === 'overview' && (
            <>
              {/* Quick Metrics Bar */}
              <div className="panel-metric-bar">
                <div className="panel-metric-card">
                  <span className="panel-metric-label">Status</span>
                  <span className="panel-metric-value">{lead.status || 'New'}</span>
                </div>
                <div className="panel-metric-card">
                  <span className="panel-metric-label">Intent</span>
                  <span className="panel-metric-value">{intentLabel}</span>
                </div>
                <div className="panel-metric-card">
                  <span className="panel-metric-label">Priority</span>
                  <span className="panel-metric-value">
                    {labelConfig ? (
                      <span style={{ color: labelConfig.color, display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                        <labelConfig.icon size={12} /> {labelConfig.text}
                      </span>
                    ) : 'Standard'}
                  </span>
                </div>
                <div className="panel-metric-card">
                  <span className="panel-metric-label">Latest Activity</span>
                  <span className="panel-metric-value" style={{ fontSize: '0.75rem', fontWeight: 500, color: 'var(--text-muted)' }}>
                    {timeAgo(latestActivityTs)}
                  </span>
                </div>
              </div>

              {/* Separate To-and-Fro Cards for Latest & Previous Lead Flows right in Overview */}
              {whatsappFlows.length > 0 && (
                <div className="crm-section">
                  <div className="crm-section-title" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                      <MessageCircle size={12} /> WhatsApp Lead Flows ({whatsappFlows.length})
                    </span>
                    {whatsappFlows.length > 1 && (
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        style={{ padding: '2px 8px', height: 'auto', fontSize: '0.72rem', color: 'var(--primary)' }}
                        onClick={() => setActiveTab('chat')}
                      >
                        Open all {whatsappFlows.length} cards →
                      </button>
                    )}
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {whatsappFlows.map((flow, idx) => (
                      <WhatsAppFlowCard
                        key={`ov-${flow.startedAt || idx}-${idx}`}
                        flow={flow}
                        flowNumber={whatsappFlows.length - idx}
                        isLatest={idx === 0}
                        defaultExpanded={idx === 0}
                        customerName={displayName}
                      />
                    ))}
                  </div>
                </div>
              )}

              {/* Contact Information Card */}
              <div className="crm-section">
                <div className="crm-section-title">
                  <User size={12} /> Contact Information
                </div>
                <div className="crm-field-grid">
                  <Field label="Client Full Name" value={displayName} />
                  <Field label="Intent Side" value={intentLabel} />

                  {/* Email with copy / mailto action */}
                  <div className="crm-field" style={{ gridColumn: isMobileRelay ? '1 / -1' : 'auto' }}>
                    <div className="crm-field-label">Email Address</div>
                    {isMobileRelay ? (
                      <div style={{ background: 'var(--bg-surface-subtle)', padding: '10px 12px', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border)' }}>
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, marginBottom: 4 }}>
                          <span className="badge badge-gray" style={{ fontSize: '0.65rem', fontWeight: 600 }}>via mobile.de Proxy</span>
                          <button
                            className="btn btn-ghost btn-sm"
                            style={{ padding: '2px 6px', height: 'auto', fontSize: '0.72rem' }}
                            onClick={() => copyToClipboard(lead.email, 'email')}
                          >
                            {copiedField === 'email' ? <Check size={11} color="var(--status-green-text)" /> : <Copy size={11} />}
                            {copiedField === 'email' ? 'Copied' : 'Copy'}
                          </button>
                        </div>
                        <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', fontFamily: 'monospace', wordBreak: 'break-all' }}>
                          {lead.email}
                        </div>
                        <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: 4 }}>
                          ℹ️ Anonymized proxy address provided by mobile.de. Outbound quotes automatically forward to customer inbox.
                        </div>
                      </div>
                    ) : lead.email ? (
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <a href={`mailto:${lead.email}`} className="contact-interactive-chip" title="Send email">
                          <Mail size={12} color="var(--primary)" />
                          <span>{cleanText(lead.email)}</span>
                        </a>
                        <button
                          className="btn btn-ghost btn-icon"
                          style={{ padding: 4 }}
                          onClick={() => copyToClipboard(lead.email, 'email')}
                          title="Copy email"
                        >
                          {copiedField === 'email' ? <Check size={12} color="var(--status-green-text)" /> : <Copy size={12} />}
                        </button>
                      </div>
                    ) : (
                      <span className="crm-field-value muted">—</span>
                    )}
                  </div>

                  {/* Phone with direct action */}
                  <div className="crm-field">
                    <div className="crm-field-label">Phone Number</div>
                    {lead.phone ? (
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <a href={`tel:${lead.phone}`} className="contact-interactive-chip" title="Call number">
                          <Phone size={12} color="var(--status-green-text)" />
                          <span>{cleanText(lead.phone)}</span>
                        </a>
                        <button
                          className="btn btn-ghost btn-icon"
                          style={{ padding: 4 }}
                          onClick={() => copyToClipboard(lead.phone, 'phone')}
                          title="Copy phone"
                        >
                          {copiedField === 'phone' ? <Check size={12} color="var(--status-green-text)" /> : <Copy size={12} />}
                        </button>
                      </div>
                    ) : (
                      <span className="crm-field-value muted">—</span>
                    )}
                  </div>
                </div>
              </div>

              {/* Vehicle / Inquiry Details Card */}
              <div className="crm-section">
                <div className="crm-section-title">
                  <Car size={12} /> Target Vehicle / Inquiry Details
                </div>
                <div className="crm-field-grid">
                  <Field label="Manufacturer" value={lead.manufacturer} />
                  <Field label="Model / Spec" value={lead.model} />
                  <Field label="VIN" value={lead.vin} isCode={Boolean(lead.vin)} />
                  <Field label="License Plate" value={lead.license_plate} />
                  <Field label="Mileage" value={lead.mileage ? `${lead.mileage.toLocaleString()} km` : null} />
                  <Field label="Budget / Asking" value={lead.price_limit ? `€ ${Number(lead.price_limit).toLocaleString()}` : null} />
                  {lead.initial_registration && (
                    <Field label="Initial Registration" value={lead.initial_registration} />
                  )}
                  {lead.vehicle_interest && (
                    <Field label="Vehicle Interest" value={lead.vehicle_interest} fullWidth />
                  )}
                </div>
              </div>

              {/* Lead Details Card */}
              <div className="crm-section">
                <div className="crm-section-title">
                  <Tag size={12} /> Record Metadata & Channel
                </div>
                <div className="crm-field-grid">
                  <Field label="Current Status" value={lead.status || 'New'} />
                  <div className="crm-field">
                    <div className="crm-field-label">Acquisition Channel</div>
                    <div className="crm-field-value" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      {isWhatsApp ? (
                        <>
                          <img src="/assets/whatsapp.png" alt="WhatsApp" style={{ width: 14, height: 14, objectFit: 'contain' }} />
                          <span>WhatsApp Business</span>
                        </>
                      ) : isEmail ? (
                        <>
                          <Mail size={13} color="var(--text-secondary)" />
                          <span>Strato Email</span>
                        </>
                      ) : (
                        <span>{lead.source || lead.channel || 'Manual'}</span>
                      )}
                    </div>
                  </div>
                  <Field label="First Created" value={timeAgo(lead.created_at)} />
                  {lead.founder_alerted_at && (
                    <div className="crm-field">
                      <div className="crm-field-label">Latest Qualification</div>
                      <div className="crm-field-value" style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                        <img src="/assets/whatsapp.png" alt="WhatsApp" style={{ width: 12, height: 12, objectFit: 'contain' }} />
                        <span>WhatsApp · {timeAgo(lead.founder_alerted_at)}</span>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {/* Customer Inquiry Note Card */}
              {(lead.notes || lead.message) && (
                <div className="crm-section">
                  <div className="crm-section-title">
                    <Sparkles size={12} /> Latest Summary / Note
                  </div>
                  <div className="inquiry-message-card">
                    {cleanText(lead.notes || lead.message)}
                  </div>
                </div>
              )}
            </>
          )}

          {/* ───── CHAT FLOWS TAB (Every Completed Lead Flow in Its Own Separate Card, All Expanded!) ───── */}
          {activeTab === 'chat' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              {commsLoading ? (
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 32, color: 'var(--text-muted)' }}>
                  <Loader2 size={16} className="spin" style={{ marginRight: 8 }} />
                  Loading WhatsApp conversation flows…
                </div>
              ) : whatsappFlows.length === 0 ? (
                <div className="empty-state" style={{ padding: '40px 0' }}>
                  <MessageCircle size={26} style={{ opacity: 0.35, margin: '0 auto 10px' }} />
                  <div className="empty-state-title">No WhatsApp conversation flows yet</div>
                  <div className="empty-state-sub" style={{ maxWidth: 300, margin: '6px auto 0' }}>
                    Each qualification flow (user + bot replies) is saved in its own card once completed.
                  </div>
                </div>
              ) : (
                <>
                  <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <span>Each completed qualification flow closes into its own card (newest first).</span>
                    <span>{whatsappFlows.length} card{whatsappFlows.length !== 1 ? 's' : ''}</span>
                  </div>

                  {whatsappFlows.map((flow, idx) => (
                    <WhatsAppFlowCard
                      key={`tab-${flow.startedAt || idx}-${idx}`}
                      flow={flow}
                      flowNumber={whatsappFlows.length - idx}
                      isLatest={idx === 0}
                      defaultExpanded={true}
                      customerName={displayName}
                    />
                  ))}
                </>
              )}
            </div>
          )}

          {/* ───── QUALIFICATION TAB ───── */}
          {activeTab === 'qualification' && (() => {
            const answers = lead.qualification_answers || [];

            if (answers.length === 0 && !lead.label) {
              return (
                <div className="empty-state" style={{ padding: '40px 0' }}>
                  <div style={{
                    width: 48, height: 48, borderRadius: 'var(--radius)',
                    background: 'var(--bg-surface)',
                    border: '1px solid var(--border)',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    margin: '0 auto 12px',
                    boxShadow: 'var(--shadow-xs)'
                  }}>
                    <img src="/assets/whatsapp.png" alt="WhatsApp" style={{ width: 24, height: 24, objectFit: 'contain', opacity: 0.6 }} />
                  </div>
                  <div className="empty-state-title">No qualification responses yet</div>
                  <div className="empty-state-sub" style={{ maxWidth: 300, margin: '6px auto 0' }}>
                    Qualification questions are automatically triggered when this contact messages the WhatsApp business channel.
                  </div>
                </div>
              );
            }

            return (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                {/* Scoring Assessment Card */}
                {labelConfig && (
                  <div style={{
                    padding: '14px 16px',
                    background: 'var(--bg-surface)',
                    border: '1px solid var(--border)',
                    borderRadius: 'var(--radius)',
                    display: 'flex', alignItems: 'flex-start', gap: 12,
                    boxShadow: 'var(--shadow-xs)'
                  }}>
                    <div style={{
                      width: 34, height: 34, borderRadius: 'var(--radius-sm)',
                      background: 'var(--bg-surface-subtle)',
                      border: '1px solid var(--border)',
                      display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0
                    }}>
                      <labelConfig.icon size={16} color={labelConfig.color} />
                    </div>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 3 }}>
                        <span className={`badge ${labelConfig.badgeClass}`}
                          style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontWeight: 600 }}>
                          <labelConfig.icon size={10} />
                          {labelConfig.text}
                        </span>
                        <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>Latest Qualification Score</span>
                      </div>
                      {lead.label_reason && (
                        <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', lineHeight: 1.4 }}>
                          {lead.label_reason}
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {/* Qualification Answers List */}
                <div className="crm-section">
                  <div className="crm-section-title" style={{ marginBottom: 12 }}>
                    <img src="/assets/whatsapp.png" alt="WhatsApp" style={{ width: 13, height: 13, objectFit: 'contain' }} />
                    Latest Qualification Q&A
                  </div>

                  {answers.length > 0 ? (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 0, borderRadius: 'var(--radius-sm)', border: '1px solid var(--border)', overflow: 'hidden' }}>
                      {answers.map((qa, i) => (
                        <div key={i} className="qual-answer-row" style={{ background: i % 2 === 0 ? 'var(--bg-surface)' : 'var(--bg-surface-subtle)' }}>
                          <div className="qual-answer-q">Question {i + 1}</div>
                          <div className="qual-answer-question">{qa.question}</div>
                          <div className="qual-answer-value">
                            <ArrowRight size={13} color="var(--primary)" />
                            {qa.answer}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)', padding: '12px 0' }}>
                      No direct question answers recorded yet.
                    </div>
                  )}
                </div>

                {/* Channel Follow-up Status */}
                <div className="crm-section">
                  <div className="crm-section-title">
                    <Clock size={12} /> Channel Automation Status
                  </div>
                  <div className="crm-field-grid">
                    <div className="crm-field">
                      <div className="crm-field-label">24-Hour Reminder</div>
                      <div className="crm-field-value" style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                        {lead.reminder_sent_at ? (
                          <>
                            <CheckCircle size={12} color="var(--status-green-text)" />
                            <span>Dispatched · {timeAgo(lead.reminder_sent_at)}</span>
                          </>
                        ) : (
                          <>
                            <Clock size={12} color="var(--text-muted)" />
                            <span style={{ color: 'var(--text-muted)' }}>Not dispatched</span>
                          </>
                        )}
                      </div>
                    </div>

                    <div className="crm-field">
                      <div className="crm-field-label">Founder Mobile Alert</div>
                      <div className="crm-field-value" style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                        {lead.founder_alerted_at ? (
                          <>
                            <img src="/assets/whatsapp.png" alt="WhatsApp" style={{ width: 12, height: 12, objectFit: 'contain' }} />
                            <span>WhatsApp Alert · {timeAgo(lead.founder_alerted_at)}</span>
                          </>
                        ) : (
                          <span style={{ color: 'var(--text-muted)' }}>Pending qualification</span>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            );
          })()}

          {/* ───── ACTIVITY TAB ───── */}
          {activeTab === 'activity' && (
            <>
              <div className="crm-section">
                <div className="crm-section-title">
                  <Clock size={12} /> Lifecycle History
                </div>
                <div className="activity-feed">
                  {lead.founder_alerted_at && (
                    <div className="activity-item">
                      <div className="activity-icon">
                        <CheckCircle size={12} color="var(--status-green-text)" />
                      </div>
                      <div className="activity-content">
                        <div className="activity-title">Latest WhatsApp Qualification Completed</div>
                        <div className="activity-sub">
                          {lead.label_reason || lead.notes || 'Qualified via WhatsApp'}
                        </div>
                      </div>
                      <div className="activity-time">{timeAgo(lead.founder_alerted_at)}</div>
                    </div>
                  )}
                  <div className="activity-item">
                    <div className="activity-icon">
                      <User size={12} color="var(--text-muted)" />
                    </div>
                    <div className="activity-content">
                      <div className="activity-title">First Inbound Contact Created</div>
                      <div className="activity-sub">
                        Channel: {lead.channel || 'Manual'} · {lead.source || 'Default'}
                      </div>
                    </div>
                    <div className="activity-time">{timeAgo(lead.created_at)}</div>
                  </div>
                </div>
              </div>

              {/* Email communications */}
              <div className="crm-section">
                <div className="crm-section-title">
                  <Mail size={12} /> Email Communications ({emails.length})
                </div>
                {commsLoading ? (
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 24, color: 'var(--text-muted)' }}>
                    <Loader2 size={16} className="spin" style={{ marginRight: 8 }} />
                    Loading linked communications…
                  </div>
                ) : emails.length === 0 ? (
                  <div className="empty-state" style={{ padding: '20px 0' }}>
                    <Mail size={22} style={{ opacity: 0.3 }} />
                    <div className="empty-state-title" style={{ fontSize: '0.85rem' }}>No email correspondence</div>
                    <div className="empty-state-sub">Emails synchronized via Strato matching this address appear here.</div>
                  </div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {emails.map(msg => (
                      <EmailViewCard key={msg.id} msg={msg} />
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>

        {/* ── Fixed Footer Action Bar ── */}
        <div className="crm-detail-footer">
          <button className="btn btn-secondary" onClick={onClose}>
            Cancel
          </button>
          {!isSpam && (
            <>
              {onEdit && (
                <button className="btn btn-secondary" onClick={() => onEdit(lead)}>
                  Edit Lead
                </button>
              )}
              <button
                className="btn btn-primary"
                onClick={() => onConvert(lead)}
                disabled={converting}
                title="Convert this lead into a Deal & Project"
              >
                {converting ? (
                  <Loader2 size={14} className="spin" />
                ) : (
                  <Sparkles size={14} />
                )}
                Convert to Deal
              </button>
            </>
          )}
        </div>
      </aside>
    </>
  );
}
