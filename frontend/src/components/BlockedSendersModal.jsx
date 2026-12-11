import { useEffect, useRef, useState } from 'react';
import {
  ShieldBan,
  ShieldCheck,
  Ban,
  AtSign,
  Globe,
  FolderSync,
  Trash2,
  Search,
  Info,
  X,
} from 'lucide-react';

/**
 * BlockedSendersModal — Frappe Espresso styled dialog for managing
 * custom blocked email addresses / domains and Strato Spam folder sync.
 */
export default function BlockedSendersModal({
  open,
  onClose,
  blockedRules = [],
  pattern,
  onPatternChange,
  syncStrato,
  onSyncStratoChange,
  busy = false,
  onBlock,
  onUnblock,
}) {
  const inputRef = useRef(null);
  const [ruleSearch, setRuleSearch] = useState('');
  const [unblockingPattern, setUnblockingPattern] = useState(null);

  useEffect(() => {
    if (!open) {
      setRuleSearch('');
      setUnblockingPattern(null);
      return;
    }
    const timer = setTimeout(() => inputRef.current?.focus(), 60);
    return () => clearTimeout(timer);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose?.();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const trimmedPattern = (pattern || '').trim();
  const normalizedQuery = ruleSearch.trim().toLowerCase();
  const filteredRules = normalizedQuery
    ? blockedRules.filter((r) => (r.pattern || '').toLowerCase().includes(normalizedQuery))
    : blockedRules;

  const emailCount = blockedRules.filter((r) => (r.pattern || '').includes('@')).length;
  const domainCount = blockedRules.length - emailCount;

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!trimmedPattern || busy) return;
    onBlock?.(pattern, syncStrato);
  };

  const handleUnblockClick = async (pat) => {
    setUnblockingPattern(pat);
    try {
      await onUnblock?.(pat);
    } finally {
      setUnblockingPattern(null);
    }
  };

  return (
    <div
      className="modal-overlay"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose?.();
      }}
    >
      <div
        className="modal blocker-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="blocker-modal-title"
        onClick={(e) => e.stopPropagation()}
      >
        {/* ── Header ── */}
        <div className="modal-header blocker-modal-header">
          <div className="blocker-header-identity">
            <div className="blocker-header-icon" aria-hidden="true">
              <ShieldBan size={17} strokeWidth={2.1} />
            </div>
            <div className="blocker-header-text">
              <h3 id="blocker-modal-title" className="modal-title">
                Blocked Senders &amp; Strato Spam Sync
              </h3>
              <p className="blocker-header-subtitle">
                Route unwanted addresses or domains straight to Suspected Spam
              </p>
            </div>
          </div>
          <button
            type="button"
            className="btn-icon"
            onClick={onClose}
            aria-label="Close modal"
          >
            <X size={16} />
          </button>
        </div>

        {/* ── Body ── */}
        <div className="modal-body blocker-modal-body">
          {/* Composer Card */}
          <form onSubmit={handleSubmit} className="blocker-composer-card">
            <div className="blocker-composer-label-row">
              <label htmlFor="blocker-pattern-input" className="blocker-field-label">
                Email address or domain
              </label>
              <div className="blocker-example-chips">
                <button
                  type="button"
                  className="blocker-code-chip"
                  onClick={() => onPatternChange?.('promo@site.de')}
                  title="Use example email format"
                >
                  promo@site.de
                </button>
                <span className="blocker-chip-sep">or</span>
                <button
                  type="button"
                  className="blocker-code-chip"
                  onClick={() => onPatternChange?.('site.de')}
                  title="Use example domain format"
                >
                  site.de
                </button>
              </div>
            </div>

            <div className="blocker-input-row">
              <div className="blocker-input-wrap">
                <AtSign size={14} className="blocker-input-icon" aria-hidden="true" />
                <input
                  id="blocker-pattern-input"
                  ref={inputRef}
                  className="input blocker-input"
                  value={pattern}
                  onChange={(e) => onPatternChange?.(e.target.value)}
                  placeholder="e.g. newsletter@domain.de or domain.de"
                  autoComplete="off"
                  spellCheck={false}
                />
              </div>
              <button
                type="submit"
                className="btn btn-primary blocker-submit-btn"
                disabled={busy || !trimmedPattern}
              >
                <Ban size={13} strokeWidth={2.2} />
                <span>{busy ? 'Blocking…' : 'Block'}</span>
              </button>
            </div>

            <label className="blocker-sync-option">
              <input
                type="checkbox"
                className="blocker-checkbox-native"
                checked={syncStrato}
                onChange={(e) => onSyncStratoChange?.(e.target.checked)}
              />
              <span className="blocker-sync-icon" aria-hidden="true">
                <FolderSync size={15} strokeWidth={2} />
              </span>
              <span className="blocker-sync-copy">
                <span className="blocker-sync-title">
                  Sync with Strato Webmail Spam folder
                </span>
                <span className="blocker-sync-desc">
                  Also move existing &amp; future matching emails out of your Strato inbox
                </span>
              </span>
              <span
                className={`blocker-switch ${syncStrato ? 'is-on' : ''}`}
                aria-hidden="true"
              >
                <span className="blocker-switch-thumb" />
              </span>
            </label>
          </form>

          {/* Active Rules Section */}
          <div className="blocker-rules-section">
            <div className="blocker-rules-header">
              <div className="blocker-rules-title-group">
                <span className="blocker-rules-title">Active Block Rules</span>
                <span className="blocker-count-pill">{blockedRules.length}</span>
              </div>

              {blockedRules.length > 0 && (
                <div className="blocker-rules-meta">
                  {emailCount > 0 && <span>{emailCount} email</span>}
                  {emailCount > 0 && domainCount > 0 && <span aria-hidden="true">·</span>}
                  {domainCount > 0 && <span>{domainCount} domain</span>}
                </div>
              )}
            </div>

            {blockedRules.length > 4 && (
              <div className="blocker-rules-search">
                <Search size={13} className="blocker-rules-search-icon" aria-hidden="true" />
                <input
                  type="text"
                  className="input blocker-rules-search-input"
                  value={ruleSearch}
                  onChange={(e) => setRuleSearch(e.target.value)}
                  placeholder="Filter blocked senders…"
                />
                {ruleSearch && (
                  <button
                    type="button"
                    className="blocker-rules-search-clear"
                    onClick={() => setRuleSearch('')}
                    aria-label="Clear filter"
                  >
                    <X size={12} />
                  </button>
                )}
              </div>
            )}

            {blockedRules.length === 0 ? (
              <div className="blocker-empty-state">
                <div className="blocker-empty-icon" aria-hidden="true">
                  <ShieldCheck size={20} strokeWidth={1.9} />
                </div>
                <div className="blocker-empty-title">No custom blocked senders yet</div>
                <p className="blocker-empty-desc">
                  Add an address or full domain above to automatically quarantine matching emails
                  into <strong>Suspected Spam</strong>.
                </p>
              </div>
            ) : filteredRules.length === 0 ? (
              <div className="blocker-empty-state blocker-empty-state--compact">
                <div className="blocker-empty-title">No matching rules</div>
                <p className="blocker-empty-desc">
                  Nothing in your block list matches &ldquo;{ruleSearch}&rdquo;.
                </p>
              </div>
            ) : (
              <div className="blocker-rules-list" role="list">
                {filteredRules.map((rule) => {
                  const isEmail = (rule.pattern || '').includes('@');
                  const isStratoSynced = rule.sync_to_strato !== false;
                  const isRemoving = unblockingPattern === rule.pattern;

                  return (
                    <div
                      key={rule.pattern}
                      className="blocker-rule-row"
                      role="listitem"
                    >
                      <div className="blocker-rule-left">
                        <span
                          className={`blocker-rule-type-icon ${isEmail ? 'is-email' : 'is-domain'}`}
                          title={isEmail ? 'Email address rule' : 'Domain-wide rule'}
                        >
                          {isEmail ? <AtSign size={13} /> : <Globe size={13} />}
                        </span>
                        <div className="blocker-rule-info">
                          <span className="blocker-rule-pattern">{rule.pattern}</span>
                          <div className="blocker-rule-tags">
                            <span className="blocker-rule-kind">
                              {isEmail ? 'Address' : 'Domain'}
                            </span>
                            {isStratoSynced ? (
                              <span className="blocker-sync-badge is-synced">
                                Strato Spam Sync
                              </span>
                            ) : (
                              <span className="blocker-sync-badge">CRM Only</span>
                            )}
                          </div>
                        </div>
                      </div>

                      <button
                        type="button"
                        className="btn btn-secondary btn-sm blocker-unblock-btn"
                        disabled={isRemoving}
                        onClick={() => handleUnblockClick(rule.pattern)}
                      >
                        <Trash2 size={12} />
                        <span>{isRemoving ? 'Removing…' : 'Unblock'}</span>
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* ── Footer ── */}
        <div className="modal-footer blocker-modal-footer">
          <div className="blocker-footer-hint">
            <Info size={13} />
            <span>Applies to both existing &amp; incoming emails</span>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={onClose}
          >
            Done
          </button>
        </div>
      </div>
    </div>
  );
}
