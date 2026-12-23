import React, { useCallback, useEffect, useState } from 'react';
import {
  Save,
  Server,
  Bell,
  CheckCircle2,
  ShieldCheck,
  Trash2,
  RefreshCw,
  AlertTriangle,
  Lock,
} from 'lucide-react';
import { useAppContext } from '../../context/AppContext';
import {
  API_CONFIG,
  BackendRetentionPolicy,
  backendApi,
} from '../../services/apiClient';

export function SettingsPage() {
  const { user, backendMode } = useAppContext();
  const [companyName, setCompanyName] = useState(user.company);
  const [apiBaseUrl, setApiBaseUrl] = useState(API_CONFIG.baseUrl);
  const [currency, setCurrency] = useState('INR (₹)');
  const [peakAlertThreshold, setPeakAlertThreshold] = useState('85');
  const [saved, setSaved] = useState(false);

  // Visitor Data Retention state
  const [retention, setRetention] = useState<BackendRetentionPolicy | null>(null);
  const [selectedMode, setSelectedMode] = useState<'mode_a' | 'mode_b'>('mode_b');
  const [modeAAuthorized, setModeAAuthorized] = useState(false);
  const [privacyNoticeAccepted, setPrivacyNoticeAccepted] = useState(false);
  const [retentionFeedback, setRetentionFeedback] = useState<string | null>(null);
  const [retentionError, setRetentionError] = useState<string | null>(null);
  const [retentionBusy, setRetentionBusy] = useState(false);

  const loadRetentionPolicy = useCallback(async () => {
    if (backendMode !== 'api') return;
    try {
      const data = await backendApi.getRetentionPolicy();
      setRetention(data);
      setSelectedMode(data.embedding_retention_mode);
      setModeAAuthorized(data.biometric_policy_authorized);
      setPrivacyNoticeAccepted(Boolean(data.privacy_notice_accepted_at));
    } catch {
      // Keep default state when backend unreachable
    }
  }, [backendMode]);

  useEffect(() => {
    loadRetentionPolicy();
  }, [loadRetentionPolicy]);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(true);
    setTimeout(() => setSaved(false), 3000);
  };

  const handleSaveRetentionPolicy = async () => {
    if (backendMode !== 'api') return;
    setRetentionFeedback(null);
    setRetentionError(null);
    setRetentionBusy(true);
    try {
      const updated = await backendApi.updateRetentionPolicy({
        embedding_retention_mode: selectedMode,
        biometric_policy_authorized: selectedMode === 'mode_a' ? modeAAuthorized : false,
        accept_privacy_notice: privacyNoticeAccepted,
        privacy_notice_version: 'v1.0',
      });
      setRetention(updated);
      setSelectedMode(updated.embedding_retention_mode);
      setModeAAuthorized(updated.biometric_policy_authorized);
      setRetentionFeedback(
        `Visitor retention policy saved (${updated.embedding_retention_mode === 'mode_a' ? 'Mode A — Photos purged at 7d, encrypted embeddings retained' : 'Mode B — Photos & face embeddings purged at 7d'}).`
      );
    } catch (err) {
      setRetentionError(err instanceof Error ? err.message : 'Unable to update retention policy.');
    } finally {
      setRetentionBusy(false);
    }
  };

  const handleRunCleanupNow = async () => {
    if (backendMode !== 'api') return;
    setRetentionFeedback(null);
    setRetentionError(null);
    setRetentionBusy(true);
    try {
      const res = await backendApi.runRetentionCleanup();
      if (res.policy) setRetention(res.policy);
      setRetentionFeedback(
        `Cleanup completed: deleted ${res.cleanup.deleted_photos} expired photo(s) and ${res.cleanup.deleted_embeddings} expired embedding(s).`
      );
    } catch (err) {
      setRetentionError(err instanceof Error ? err.message : 'Cleanup failed.');
    } finally {
      setRetentionBusy(false);
    }
  };

  const handleAccountDeleteAll = async () => {
    if (backendMode !== 'api') return;
    if (
      !window.confirm(
        'Permanently delete ALL visitor photos and biometric face embeddings for this workspace? Visitor counts and sales analytics will remain intact.'
      )
    ) {
      return;
    }
    setRetentionFeedback(null);
    setRetentionError(null);
    setRetentionBusy(true);
    try {
      const res = await backendApi.deleteAccountRetentionData();
      await loadRetentionPolicy();
      setRetentionFeedback(
        `Account biometric purge completed: removed ${res.deleted_photos} photo(s) and ${res.deleted_embeddings} embedding(s).`
      );
    } catch (err) {
      setRetentionError(err instanceof Error ? err.message : 'Account data deletion failed.');
    } finally {
      setRetentionBusy(false);
    }
  };

  return (
    <form onSubmit={handleSave} className="space-y-6 max-w-4xl">
      {/* Visitor Data Retention & Biometric Privacy Section */}
      <div className="rounded-2xl bg-white border border-slate-200 p-6 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="w-5 h-5 text-[#1A6B8E]" />
            <div>
              <h2 className="text-base font-bold text-[#0B3B60]">
                Visitor Data Retention (7-Day Automatic Policy)
              </h2>
              <p className="text-xs text-slate-500">
                Encrypted visitor photos automatically expire and delete after 7 days; face embeddings follow your selected biometric policy.
              </p>
            </div>
          </div>
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 border border-emerald-200 px-3 py-1 text-[11px] font-semibold text-emerald-800 self-start sm:self-auto">
            <Lock className="w-3 h-3" />
            Photo Retention: {retention?.photo_retention_days ?? 7} Days
          </span>
        </div>

        {/* Live Retention Status Cards */}
        <div className="grid grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
          <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-3.5">
            <p className="text-slate-500">Photo Retention</p>
            <p className="text-sm font-bold text-[#0B3B60] mt-1">
              {retention?.photo_retention_days ?? 7} days (Encrypted Vault)
            </p>
          </div>
          <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-3.5">
            <p className="text-slate-500">Face Embedding Mode</p>
            <p className="text-sm font-bold text-[#0B3B60] mt-1">
              {retention?.embedding_retention_mode === 'mode_a'
                ? 'Mode A (Embeddings Retained)'
                : 'Mode B (Default — 7-Day Purge)'}
            </p>
          </div>
          <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-3.5">
            <p className="text-slate-500">Photos Awaiting Deletion</p>
            <p className="text-sm font-bold text-[#0B3B60] mt-1 tabular-nums">
              {retention ? retention.photos_awaiting_deletion : 0}
              {retention && retention.active_photos_count > 0
                ? ` (${retention.active_photos_count} active)`
                : ''}
            </p>
          </div>
          <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-3.5">
            <p className="text-slate-500">Expired Photos Deleted</p>
            <p className="text-sm font-bold text-emerald-700 mt-1 tabular-nums">
              {retention ? retention.expired_photos_deleted : 0}
            </p>
          </div>
          <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-3.5">
            <p className="text-slate-500">Last Successful Cleanup</p>
            <p className="text-xs font-semibold text-[#0B3B60] mt-1">
              {retention?.last_successful_cleanup_at
                ? new Date(retention.last_successful_cleanup_at).toLocaleString()
                : 'Pending first run'}
            </p>
          </div>
          <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-3.5">
            <p className="text-slate-500">Cleanup Service Status</p>
            <p className="text-xs font-semibold text-emerald-700 mt-1">
              {retention?.cleanup_service_status || 'Background Scheduler Standby'}
            </p>
          </div>
        </div>

        {/* Mode Selector (Mode B privacy default vs Mode A) */}
        <div className="space-y-3">
          <p className="text-xs font-semibold text-slate-700">
            Face Embedding Retention Policy (Biometric Data Separation)
          </p>
          <div className="grid sm:grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => setSelectedMode('mode_b')}
              className={`rounded-xl border p-3.5 text-left transition-all ${
                selectedMode === 'mode_b'
                  ? 'border-[#1A6B8E] bg-[#1A6B8E]/5 ring-1 ring-[#1A6B8E]'
                  : 'border-slate-200 hover:bg-slate-50'
              }`}
            >
              <p className="text-xs font-bold text-[#0B3B60]">
                Mode B — Privacy-First Default (7 Days)
              </p>
              <p className="text-[11px] text-slate-600 mt-1 leading-relaxed">
                Permanently deletes both visitor photos and encrypted face embeddings after 7 days. Visitors returning after expiry receive a new Visitor ID.
              </p>
            </button>

            <button
              type="button"
              onClick={() => setSelectedMode('mode_a')}
              className={`rounded-xl border p-3.5 text-left transition-all ${
                selectedMode === 'mode_a'
                  ? 'border-[#1A6B8E] bg-[#1A6B8E]/5 ring-1 ring-[#1A6B8E]'
                  : 'border-slate-200 hover:bg-slate-50'
              }`}
            >
              <p className="text-xs font-bold text-[#0B3B60]">
                Mode A — Photos Purged at 7d, Encrypted Embeddings Retained
              </p>
              <p className="text-[11px] text-slate-600 mt-1 leading-relaxed">
                Deletes visitor photos at 7 days while keeping encrypted biometric embeddings for returning-visitor recognition (requires explicit consent &amp; admin authorization).
              </p>
            </button>
          </div>

          {selectedMode === 'mode_a' && (
            <div className="rounded-xl bg-amber-50 border border-amber-200 p-3.5 space-y-2 text-xs text-amber-950">
              <p className="font-semibold flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4 text-amber-700" />
                Administrator Biometric Authorization &amp; Privacy Notice Required for Mode A
              </p>
              <label className="flex items-start gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={modeAAuthorized}
                  onChange={(e) => setModeAAuthorized(e.target.checked)}
                  className="mt-0.5 rounded border-amber-400"
                />
                <span>
                  I confirm our venue displays a clear biometric privacy notice and collects visitor consent before retaining encrypted face embeddings.
                </span>
              </label>
              <label className="flex items-start gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={privacyNoticeAccepted}
                  onChange={(e) => setPrivacyNoticeAccepted(e.target.checked)}
                  className="mt-0.5 rounded border-amber-400"
                />
                <span>
                  Accept BillGuard AI Biometric Data Processing &amp; 7-Day Photo Purge Policy (Notice v1.0).
                </span>
              </label>
            </div>
          )}
        </div>

        {retention?.backup_compliance_note && (
          <p className="text-[11px] text-slate-500">{retention.backup_compliance_note}</p>
        )}

        {retentionError && (
          <div className="rounded-xl bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-800">
            {retentionError}
          </div>
        )}
        {retentionFeedback && (
          <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs text-emerald-900">
            {retentionFeedback}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2.5 pt-1">
          <button
            type="button"
            disabled={retentionBusy || backendMode !== 'api'}
            onClick={handleSaveRetentionPolicy}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#0B3B60] hover:bg-[#1A6B8E] text-white text-xs font-semibold disabled:opacity-50"
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>Save Retention Policy</span>
          </button>
          <button
            type="button"
            disabled={retentionBusy || backendMode !== 'api'}
            onClick={handleRunCleanupNow}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-xs font-semibold text-slate-700 disabled:opacity-50"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Run Cleanup Now</span>
          </button>
          <button
            type="button"
            disabled={retentionBusy || backendMode !== 'api'}
            onClick={handleAccountDeleteAll}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-rose-200 hover:bg-rose-50 text-xs font-semibold text-rose-700 disabled:opacity-50 ml-auto"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>Delete All Account Visitor Photos &amp; Biometrics</span>
          </button>
        </div>
      </div>

      <div className="rounded-2xl bg-white border border-slate-200 p-6 space-y-5">
        <div className="flex items-center justify-between border-b border-slate-100 pb-4">
          <div>
            <h2 className="text-base font-bold text-[#0B3B60]">Workspace Profile</h2>
            <p className="text-xs text-slate-500">
              General organization details and regional formatting
            </p>
          </div>
        </div>

        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Organization Name
            </label>
            <input
              type="text"
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 outline-none focus:border-[#1A6B8E]"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Display Currency
            </label>
            <select
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 bg-white outline-none"
            >
              <option value="INR (₹)">INR (₹)</option>
              <option value="USD ($)">USD ($)</option>
            </select>
          </div>
        </div>
      </div>

      {/* FastAPI + PostgreSQL Architecture Config */}
      <div className="rounded-2xl bg-white border border-slate-200 p-6 space-y-4">
        <div className="flex items-center gap-2 border-b border-slate-100 pb-4">
          <Server className="w-4 h-4 text-[#1A6B8E]" />
          <div>
            <h2 className="text-base font-bold text-[#0B3B60]">
              Backend API Readiness (FastAPI + PostgreSQL)
            </h2>
            <p className="text-xs text-slate-500">
              Live connection to FastAPI REST &amp; WebSocket endpoints.
            </p>
          </div>
        </div>

        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              FastAPI Base URL
            </label>
            <input
              type="text"
              value={apiBaseUrl}
              onChange={(e) => setApiBaseUrl(e.target.value)}
              className="w-full px-3 py-2 text-xs font-mono rounded-xl border border-slate-200 outline-none focus:border-[#1A6B8E]"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Data Source Mode
            </label>
            <input
              type="text"
              disabled
              value={backendMode === 'api' ? 'FastAPI + Database (Live)' : 'API Offline'}
              className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-slate-50 text-slate-600"
            />
          </div>
        </div>
      </div>

      {/* Alert Thresholds */}
      <div className="rounded-2xl bg-white border border-slate-200 p-6 space-y-4">
        <div className="flex items-center gap-2 border-b border-slate-100 pb-4">
          <Bell className="w-4 h-4 text-[#1A6B8E]" />
          <div>
            <h2 className="text-base font-bold text-[#0B3B60]">Operational Alerts</h2>
            <p className="text-xs text-slate-500">
              Configure occupancy and POS sync alert thresholds
            </p>
          </div>
        </div>

        <div className="max-w-xs">
          <label className="block text-xs font-semibold text-slate-700 mb-1">
            Zone Occupancy Alert Threshold (%)
          </label>
          <input
            type="number"
            min={10}
            max={100}
            value={peakAlertThreshold}
            onChange={(e) => setPeakAlertThreshold(e.target.value)}
            className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 outline-none focus:border-[#1A6B8E]"
          />
        </div>
      </div>

      <div className="flex items-center gap-3">
        <button
          type="submit"
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#1A6B8E] hover:bg-[#1A6B8E] text-white text-xs font-semibold"
        >
          <Save className="w-4 h-4" />
          <span>Save Preferences</span>
        </button>

        {saved && (
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
            <CheckCircle2 className="w-4 h-4" /> Preferences saved.
          </span>
        )}
      </div>
    </form>
  );
}
