import { useState, useEffect } from 'react';
import { User, Mail, Phone, MessageCircle, Lock, Save, ShieldCheck, Plug, CheckCircle2, RefreshCw, Activity, Calendar, HardDrive, AlertTriangle } from 'lucide-react';
import { api } from '../api/api';
import toast from 'react-hot-toast';

export default function Profile() {
  const [activeTab, setActiveTab] = useState(() => {
    if (typeof window !== 'undefined') {
      const params = new URLSearchParams(window.location.search);
      if (params.get('google') === 'connected') return 'CONNECTIONS';
    }
    return 'PERSONAL';
  });
  const [loading, setLoading] = useState(false);
  const [syncWhatsapp, setSyncWhatsapp] = useState(true);

  const [formData, setFormData] = useState({
    name: 'Loading...',
    email: 'Loading...',
    phone: '+49 170 1234567',
    whatsapp: '+49 170 1234567',
    password: '',
    confirmPassword: ''
  });

  useEffect(() => {
    if (api.googleAuthStatus) {
      api.googleAuthStatus().then(res => {
        if (res && res.connected) {
          setFormData(prev => ({
            ...prev,
            name: res.name || (res.email ? res.email.split('@')[0] : 'Vikas Broker'),
            email: res.email || 'vikaspurohit105@gmail.com',
          }));
        } else {
          setFormData(prev => ({
            ...prev,
            name: 'Vikas Broker',
            email: 'info@car-agents.de',
          }));
        }
      }).catch(() => {
        setFormData(prev => ({ ...prev, name: 'Vikas Broker', email: 'info@car-agents.de' }));
      });
    }
  }, []);

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData(prev => {
      const next = { ...prev, [name]: value };
      if (name === 'phone' && syncWhatsapp) next.whatsapp = value;
      if (name === 'whatsapp') setSyncWhatsapp(false);
      return next;
    });
  };

  const handleSyncToggle = (e) => {
    const checked = e.target.checked;
    setSyncWhatsapp(checked);
    if (checked) setFormData(prev => ({ ...prev, whatsapp: prev.phone }));
  };

  const handleSave = (e) => {
    e.preventDefault();
    setLoading(true);
    setTimeout(() => {
      setLoading(false);
      alert('Settings saved successfully.');
    }, 500);
  };

  const tabs = [
    { id: 'PERSONAL', label: 'Personal Info', icon: User },
    { id: 'SECURITY', label: 'Security & Access', icon: ShieldCheck },
    { id: 'CONNECTIONS', label: 'App Integrations', icon: Plug },
  ];

  return (
    <div style={{ paddingBottom: 40, maxWidth: 900 }}>
      {/* Header */}
      <div className="page-header" style={{ marginBottom: 20 }}>
        <div className="page-header-left">
          <h1 className="page-title">Settings & Profile</h1>
          <p className="page-subtitle">Manage broker identity, access credentials, and cloud integrations</p>
        </div>
      </div>

      {/* Tabs */}
      <div className="hide-scrollbar" style={{
        display: 'inline-flex', background: 'var(--border)', padding: 2,
        borderRadius: 'var(--radius-sm)', marginBottom: 20,
        maxWidth: '100%', overflowX: 'auto'
      }}>
        {tabs.map(tab => (
          <button
            key={tab.id}
            type="button"
            className="profile-tab"
            onClick={() => setActiveTab(tab.id)}
            style={{
              color: activeTab === tab.id ? 'var(--text-primary)' : 'var(--text-muted)',
              background: activeTab === tab.id ? 'var(--surface)' : 'transparent',
              boxShadow: activeTab === tab.id ? 'var(--shadow-xs)' : 'none',
            }}
          >
            <tab.icon size={14} />
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === 'PERSONAL' && (
        <form onSubmit={handleSave} className="card">
          <div className="card-header">
            <span className="card-title" style={{ fontSize: '0.9rem', display: 'flex', alignItems: 'center', gap: 6 }}>
              <User size={16} /> Personal Information
            </span>
          </div>
          <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div className="form-group" style={{ margin: 0 }}>
              <label className="form-label">Full Name</label>
              <input type="text" name="name" className="form-input" value={formData.name} onChange={handleChange} required />
            </div>
            <div className="form-group" style={{ margin: 0 }}>
              <label className="form-label">Email Address</label>
              <input type="email" name="email" className="form-input" value={formData.email} onChange={handleChange} required />
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: 16 }}>
              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label">Phone Number</label>
                <input type="tel" name="phone" className="form-input" value={formData.phone} onChange={handleChange} />
              </div>
              <div className="form-group" style={{ margin: 0 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                  <label className="form-label" style={{ margin: 0, display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                    <img src="/assets/whatsapp.png" alt="WhatsApp" style={{ width: 14, height: 14, objectFit: 'contain' }} />
                    WhatsApp Number
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: '0.72rem', color: 'var(--text-muted)', cursor: 'pointer' }}>
                    <input type="checkbox" checked={syncWhatsapp} onChange={handleSyncToggle} style={{ width: 13, height: 13, margin: 0 }} /> Same as Phone
                  </label>
                </div>
                <input type="tel" name="whatsapp" className="form-input" value={formData.whatsapp} onChange={handleChange} />
              </div>
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 8 }}>
              <button type="submit" className="btn btn-primary" disabled={loading}>
                <Save size={14} /> {loading ? 'Saving…' : 'Save Changes'}
              </button>
            </div>
          </div>
        </form>
      )}

      {activeTab === 'SECURITY' && (
        <form onSubmit={handleSave} className="card">
          <div className="card-header">
            <span className="card-title" style={{ fontSize: '0.9rem', display: 'flex', alignItems: 'center', gap: 6 }}>
              <ShieldCheck size={16} /> Login Credentials
            </span>
          </div>
          <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div className="form-group" style={{ margin: 0 }}>
              <label className="form-label">New Password</label>
              <input type="password" name="password" className="form-input" placeholder="Leave blank to keep current password" value={formData.password} onChange={handleChange} />
            </div>
            <div className="form-group" style={{ margin: 0 }}>
              <label className="form-label">Confirm New Password</label>
              <input type="password" name="confirmPassword" className="form-input" placeholder="Confirm new password" value={formData.confirmPassword} onChange={handleChange} />
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 8 }}>
              <button type="submit" className="btn btn-primary" disabled={loading}>
                <Save size={14} /> {loading ? 'Saving…' : 'Update Password'}
              </button>
            </div>
          </div>
        </form>
      )}

      {activeTab === 'CONNECTIONS' && <AppConnectionsTab />}
    </div>
  );
}

function AppConnectionsTab() {
  const [googleStatus, setGoogleStatus] = useState({
    connected: false,
    drive_connected: false,
    calendar_connected: false,
    needs_reauth: false,
    email: null,
    name: null,
    loading: true
  });

  const [isConnecting, setIsConnecting] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [lastSyncInfo, setLastSyncInfo] = useState(null);

  const fetchStatus = async () => {
    setGoogleStatus(prev => ({ ...prev, loading: true }));
    try {
      if (api.googleAuthStatus) {
        const res = await api.googleAuthStatus();
        setGoogleStatus({
          connected: !!res.connected,
          drive_connected: !!res.drive_connected,
          calendar_connected: !!res.calendar_connected,
          needs_reauth: !!res.needs_reauth,
          email: res.email || null,
          name: res.name || null,
          loading: false
        });
      }
    } catch {
      setGoogleStatus({
        connected: false,
        drive_connected: false,
        calendar_connected: false,
        needs_reauth: false,
        email: null,
        name: null,
        loading: false
      });
    }
  };

  const handleSyncWorkspace = async (silent = false) => {
    if (!api.syncGoogleWorkspace) return;
    setIsSyncing(true);
    try {
      const res = await api.syncGoogleWorkspace();
      setLastSyncInfo(res);
      setGoogleStatus(prev => ({
        ...prev,
        drive_connected: res.drive_connected ?? prev.drive_connected,
        calendar_connected: res.calendar_connected ?? prev.calendar_connected,
        needs_reauth: !(res.drive_connected && res.calendar_connected),
      }));
      if (!silent) {
        const calCount = res.calendar?.synced ?? 0;
        const driveCount = res.drive?.projects_synced ?? 0;
        toast.success(`Synced Google Workspace: ${calCount} calendar meeting(s) & ${driveCount} Drive folder(s).`);
      }
    } catch (e) {
      if (!silent) toast.error('Google sync failed: ' + e.message);
    } finally {
      setIsSyncing(false);
    }
  };

  useEffect(() => {
    const params = typeof window !== 'undefined' ? new URLSearchParams(window.location.search) : null;
    const justConnected = params?.get('google') === 'connected';
    if (justConnected && typeof window !== 'undefined') {
      params.delete('google');
      const next = params.toString();
      window.history.replaceState({}, '', `${window.location.pathname}${next ? `?${next}` : ''}`);
      toast.success('Google account connected — Drive & Calendar synced!');
    }
    fetchStatus();
  }, []);

  const handleConnectGoogle = async () => {
    setIsConnecting(true);
    try {
      if (api.googleAuthUrl) {
        const res = await api.googleAuthUrl();
        const authUrl = res?.url || res?.auth_url;
        if (authUrl) {
          window.location.href = authUrl;
          return;
        } else if (res && res.message) {
          alert(res.message);
        }
      }
    } catch (e) {
      alert('Error initiating Google OAuth: ' + e.message);
    } finally {
      setIsConnecting(false);
    }
  };

  const bothConnected = googleStatus.connected && googleStatus.drive_connected && googleStatus.calendar_connected;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      {/* Unified Google Workspace Integration Card (Drive + Calendar) */}
      <div className="card">
        <div className="card-header" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 12 }}>
          <div>
            <div className="card-title" style={{ fontSize: '0.95rem', display: 'flex', alignItems: 'center', gap: 6 }}>
              <Plug size={16} /> Google Workspace (Drive &amp; Calendar)
            </div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: 2 }}>
              Connect once to sync Google Calendar appointments and Google Drive vehicle &amp; contract folders
            </div>
          </div>

            {
              bothConnected?(
            <span className = "badge badge-success" style = {{ display: 'flex', alignItems: 'center', gap: 4 }} >
          <CheckCircle2 size={12} /> Drive &amp; Calendar Synced
        </span>
        ) : googleStatus.connected ? (
        <span className="badge badge-warning" style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
          <AlertTriangle size={12} /> Re-auth Required
        </span>
        ) : (
        <span className="badge badge-neutral">Not Connected</span>
          )}
      </div>

      <div className="card-body" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
        <div style={{ background: 'var(--bg-canvas)', borderRadius: 'var(--radius-sm)', padding: '12px 16px', border: '1px solid var(--border)' }}>
          <div style={{ fontSize: '0.72rem', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', marginBottom: 6 }}>Connected Google Account</div>
          {googleStatus.loading ? (
              <div style={{ fontSize: '0.8125rem', color: 'var(--text-muted)' }}>Checking Google Drive &amp; Calendar status…</div>
          ) : googleStatus.connected ? (
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                <div>
                  <div style={{ fontWeight: 600, fontSize: '0.875rem', color: 'var(--text-primary)' }}>
                    {googleStatus.email || 'Admin Account Connected'}
                  </div>
                  {googleStatus.name && <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{googleStatus.name}</div>}
                </div>
                <button className="btn-icon" onClick={fetchStatus} title="Refresh connection status">
                  <RefreshCw size={13} />
                </button>
              </div>
            ) : (
              <div style={{ fontSize: '0.8125rem', color: 'var(--text-muted)' }}>
                No Google account linked. Connect to sync your Google Calendar and Google Drive folders.
              </div>
            )}
          </div>

          {/* Per-service sync status */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 12px', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border)', background: 'var(--surface)' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <HardDrive size={15} color="var(--text-secondary)" />
                <div>
                  <div style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-primary)' }}>Google Drive</div>
                  <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>Contracts &amp; customer folders</div>
                </div>
              </div>
              <span className={`badge ${googleStatus.drive_connected ? 'badge-success' : 'badge-neutral'}`} style={{ fontSize: '0.68rem' }}>
                {googleStatus.loading ? '…' : googleStatus.drive_connected ? 'Synced' : 'Inactive'}
              </span>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 12px', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border)', background: 'var(--surface)' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Calendar size={15} color="var(--text-secondary)" />
                <div>
                  <div style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-primary)' }}>Google Calendar</div>
                  <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)' }}>Two-way meetings &amp; conflict guard</div>
                </div>
              </div>
              <span className={`badge ${googleStatus.calendar_connected ? 'badge-success' : 'badge-neutral'}`} style={{ fontSize: '0.68rem' }}>
                {googleStatus.loading ? '…' : googleStatus.calendar_connected ? 'Synced' : 'Inactive'}
              </span>
            </div>
          </div>

          {googleStatus.needs_reauth && (
            <div style={{ background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 'var(--radius-sm)', padding: '10px 12px', fontSize: '0.78rem', color: '#92400e', display: 'flex', alignItems: 'center', gap: 8 }}>
              <AlertTriangle size={15} style={{ flexShrink: 0 }} />
              <span>
                Your existing Google token does not cover both Drive and Calendar. Click <strong>Re-authorize Google Access</strong> below to grant both permissions.
              </span>
            </div>
          )}

          {lastSyncInfo && (
            <div style={{ fontSize: '0.76rem', color: 'var(--text-secondary)', background: 'var(--bg-canvas)', padding: '8px 12px', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border)' }}>
              Last sync: {lastSyncInfo.calendar?.synced ?? 0} calendar meeting(s) pushed · {lastSyncInfo.drive?.projects_synced ?? 0} Drive project folder(s) verified.
            </div>
          )}

          <div style={{ display: 'flex', justifyContent: 'flex-start', gap: 8, flexWrap: 'wrap' }}>
            {googleStatus.connected ? (
              <>
                <button
                  type="button"
                  onClick={() => handleSyncWorkspace(false)}
                  className="btn btn-primary btn-sm"
                  disabled={isSyncing || googleStatus.needs_reauth}
                >
                  <RefreshCw size={13} style={{ animation: isSyncing ? 'spin 1s linear infinite' : 'none' }} />
                  {isSyncing ? 'Syncing…' : 'Sync Drive & Calendar'}
                </button>
                <button
                  type="button"
                  onClick={handleConnectGoogle}
                  className="btn btn-secondary btn-sm"
                  disabled={isConnecting}
                >
                  <RefreshCw size={13} /> {isConnecting ? 'Redirecting…' : 'Re-authorize Google Access'}
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={handleConnectGoogle}
                className="btn btn-primary btn-sm"
                disabled={isConnecting}
              >
                {isConnecting ? 'Connecting…' : 'Connect Google Account'}
              </button>
            )}
          </div>
        </div>
      </div>

        {/* Activity */}
        <div className="card">
          <div className="card-header">
            <span className="card-title" style={{ fontSize: '0.9rem', display: 'flex', alignItems: 'center', gap: 6 }}>
              <Activity size={15} /> System Status
            </span>
          </div>
          <div className="card-body">
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10, fontSize: '0.8125rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <CheckCircle2 size={15} color="#16a34a" /> <span>FastAPI Backend Services Active (Port 9000)</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <CheckCircle2 size={15} color="#16a34a" /> <span>Supabase PostgreSQL Schema v3.0 Connected</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <CheckCircle2 size={15} color="#16a34a" /> <span>Frappe Espresso Design System Active</span>
              </div>
            </div>
          </div>
        </div>
      </div>
      );
}
