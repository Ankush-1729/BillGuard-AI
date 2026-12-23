import React, { useCallback, useEffect, useState } from 'react';
import {
  ScanFace,
  Users,
  UserCheck,
  ShieldCheck,
  AlertTriangle,
  Lock,
  Trash2,
  UserPlus,
  Upload,
  X,
  RefreshCw,
  Image as ImageIcon,
  Search,
} from 'lucide-react';
import { useAppContext } from '../../context/AppContext';
import {
  BackendRecognitionSummary,
  backendApi,
} from '../../services/apiClient';
import { Modal } from '../../components/common/Modal';

const EMPTY_SUMMARY: BackendRecognitionSummary = {
  visitor_dashboard: {
    unique_visitors: 0,
    first_time_visitors: 0,
    returning_visitors: 0,
    total_visits: 0,
    repeat_visitor_percentage: 0,
    repeat_visit_frequency: 0,
    total_entry_events: 0,
    total_exit_events: 0,
    visit_history: [],
  },
  staff_dashboard: {
    total_registered_staff: 0,
    staff_entry_events: 0,
    staff_exit_events: 0,
    staff_visitor_contribution: 0,
    attendance_history: [],
  },
  recognition_dashboard: {
    successful_matches: 0,
    unmatched_detections: 0,
    low_confidence_matches: 0,
    recognition_errors: 0,
    recent_logs: [],
  },
  recent_detections: [],
  privacy_policy: {
    anonymous_mode_supported: true,
    embeddings_encrypted: true,
    default_visitor_retention_days: 7,
    pseudonymous_visitor_ids: true,
  },
};

export function RecognitionPage() {
  const { backendMode, selectedLocationId, liveRevision } = useAppContext();
  const [summary, setSummary] = useState<BackendRecognitionSummary>(EMPTY_SUMMARY);
  const [visitors, setVisitors] = useState<Array<{
    id: number;
    visitor_code: string;
    visit_count: number;
    is_returning: boolean;
    consent_granted: boolean;
    verification_status?: string;
    is_demo: boolean;
    photo_status?: string;
    active_photo_count?: number;
    photo_captured_at?: string | null;
    photo_expires_at?: string | null;
    first_seen_at: string;
    last_seen_at: string;
  }>>([]);
  const [pendingMatches, setPendingMatches] = useState<Array<{
    id: number;
    decision: string;
    verification_status: string;
    candidate_visitor_code: string | null;
    confidence_score: number;
    second_best_score: number;
    threshold_used: number;
    liveness_score: number;
    quality_score: number;
    has_probe_photo: boolean;
    reason: string | null;
    created_at: string;
  }>>([]);
  const [staffList, setStaffList] = useState<Array<{
    id: number;
    staff_code: string;
    display_name: string;
    role_title: string;
    entry_events: number;
    exit_events: number;
    visitor_count_contribution: number;
    enrolled_angles: number;
    consent_granted: boolean;
    is_active: boolean;
    is_demo: boolean;
  }>>([]);
  const [activeTab, setActiveTab] = useState<'visitors' | 'staff' | 'accuracy'>('visitors');
  const [feedback, setFeedback] = useState<string | null>(null);

  // Enroll Staff Modal
  const [enrollOpen, setEnrollOpen] = useState(false);
  const [staffName, setStaffName] = useState('');
  const [staffRole, setStaffRole] = useState('Store Staff');
  const [consentChecked, setConsentChecked] = useState(true);
  const [angleImages, setAngleImages] = useState<Record<string, string>>({});

  // Reclassify Modal
  const [reclassifyEventId, setReclassifyEventId] = useState<number | null>(null);
  const [reclassifyStaffCode, setReclassifyStaffCode] = useState('STF-0001');

  // Visitor Photo Preview Modal
  const [photoPreviewVisitor, setPhotoPreviewVisitor] = useState<{
    visitor_code: string;
    photo_captured_at?: string | null;
    photo_expires_at?: string | null;
  } | null>(null);
  const [photoPreviewUrl, setPhotoPreviewUrl] = useState<string | null>(null);
  const [photoPreviewError, setPhotoPreviewError] = useState<string | null>(null);
  const [visitorPhotoRecords, setVisitorPhotoRecords] = useState<Array<{
    id: number;
    visit_id: number | null;
    status: string;
    captured_at: string;
    expires_at: string;
    quality_score: number;
    liveness_score: number;
    detector_model: string;
    url?: string;
  }>>([]);

  // Visitor Image Rematch Modal
  const [rematchOpen, setRematchOpen] = useState(false);
  const [rematchProbeImg, setRematchProbeImg] = useState<string | null>(null);
  const [rematchLoading, setRematchLoading] = useState(false);
  const [rematchError, setRematchError] = useState<string | null>(null);
  const [rematchResult, setRematchResult] = useState<{
    matched: boolean;
    threshold_used: number;
    searched_visitors: number;
    best_match: {
      visitor_code: string;
      confidence: number;
      matched: boolean;
      visit_count: number;
      is_returning: boolean;
      photo_status: string;
      last_seen_at: string;
    } | null;
    candidates: Array<{
      visitor_code: string;
      confidence: number;
      matched: boolean;
      visit_count: number;
      is_returning: boolean;
      photo_status: string;
      last_seen_at: string;
    }>;
  } | null>(null);
  const [rematchMatchedPhotoUrl, setRematchMatchedPhotoUrl] = useState<string | null>(null);

  const openVisitorPhotoModal = async (v: {
    visitor_code: string;
    photo_captured_at?: string | null;
    photo_expires_at?: string | null;
  }) => {
    setPhotoPreviewVisitor(v);
    setPhotoPreviewError(null);
    setVisitorPhotoRecords([]);
    if (photoPreviewUrl) {
      URL.revokeObjectURL(photoPreviewUrl);
      setPhotoPreviewUrl(null);
    }
    try {
      const [url, photosRes] = await Promise.all([
        backendApi.fetchVisitorPhotoUrl(v.visitor_code),
        backendApi.listVisitorPhotos(v.visitor_code).catch(() => null),
      ]);
      setPhotoPreviewUrl(url);
      if (photosRes && photosRes.photos) {
        const enriched = await Promise.all(
          photosRes.photos.map(async (p) => {
            if (p.status !== 'active') return p;
            try {
              const pUrl = await backendApi.fetchVisitorPhotoUrl(v.visitor_code, p.id);
              return { ...p, url: pUrl };
            } catch {
              return p;
            }
          })
        );
        setVisitorPhotoRecords(enriched);
      }
    } catch (err) {
      setPhotoPreviewError(err instanceof Error ? err.message : 'Unable to load visitor photo.');
    }
  };

  const closeVisitorPhotoModal = () => {
    if (photoPreviewUrl) URL.revokeObjectURL(photoPreviewUrl);
    visitorPhotoRecords.forEach((p) => {
      if (p.url) URL.revokeObjectURL(p.url);
    });
    setVisitorPhotoRecords([]);
    setPhotoPreviewUrl(null);
    setPhotoPreviewError(null);
    setPhotoPreviewVisitor(null);
  };

  const handleResolvePendingMatch = async (
    matchEventId: number,
    action: 'confirm_existing' | 'create_new' | 'reject',
    visitorCode?: string
  ) => {
    try {
      const res = await backendApi.resolveMatchEvent(matchEventId, {
        action,
        visitor_code: visitorCode,
      });
      setFeedback(
        action === 'confirm_existing'
          ? `Admin verified & linked visit to ${res.visitor_code}.`
          : action === 'create_new'
            ? `Admin created distinct visitor identity ${res.visitor_code}.`
            : 'Uncertain detection rejected.'
      );
      await loadRecognitionData();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : 'Unable to resolve match event.');
    }
  };

  const handleRematchFileChange = (file: File | null) => {
    if (!file) return;
    setRematchError(null);
    setRematchResult(null);
    if (rematchMatchedPhotoUrl) {
      URL.revokeObjectURL(rematchMatchedPhotoUrl);
      setRematchMatchedPhotoUrl(null);
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setRematchProbeImg(reader.result);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleRunRematch = async () => {
    if (!rematchProbeImg) return;
    setRematchLoading(true);
    setRematchError(null);
    if (rematchMatchedPhotoUrl) {
      URL.revokeObjectURL(rematchMatchedPhotoUrl);
      setRematchMatchedPhotoUrl(null);
    }
    try {
      const res = await backendApi.rematchVisitorImage(rematchProbeImg);
      setRematchResult(res);
      if (res.best_match && res.best_match.photo_status === 'active') {
        try {
          const url = await backendApi.fetchVisitorPhotoUrl(res.best_match.visitor_code);
          setRematchMatchedPhotoUrl(url);
        } catch {
          // Photo may have expired or be absent
        }
      }
    } catch (err) {
      setRematchError(err instanceof Error ? err.message : 'Rematch failed.');
    } finally {
      setRematchLoading(false);
    }
  };

  const loadRecognitionData = useCallback(async () => {
    if (backendMode !== 'api') return;
    try {
      const [sum, vis, stf, pend] = await Promise.all([
        backendApi.getRecognitionSummary(selectedLocationId),
        backendApi.listVisitors(),
        backendApi.listStaffProfiles(),
        backendApi.listMatchEvents('pending_verification').catch(() => []),
      ]);
      setSummary(sum);
      setVisitors(vis);
      setStaffList(stf);
      setPendingMatches(pend);
    } catch {
      // Keep fallback data if backend unreachable
    }
  }, [backendMode, selectedLocationId]);

  useEffect(() => {
    loadRecognitionData();
  }, [loadRecognitionData, liveRevision]);

  const handleAngleUpload = (angle: string, file: File | null) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setAngleImages((prev) => ({ ...prev, [angle]: reader.result as string }));
      }
    };
    reader.readAsDataURL(file);
  };

  const handleEnrollStaff = async (e: React.FormEvent) => {
    e.preventDefault();
    if (Object.keys(angleImages).length < 3) {
      setFeedback('Please upload all 3 angles (Front, Left, Right) to enroll staff recognition.');
      return;
    }
    if (backendMode === 'api') {
      const res = await backendApi.enrollStaff({
        display_name: staffName,
        role_title: staffRole,
        consent_granted: consentChecked,
        angle_images: angleImages,
      });
      setFeedback(`Enrolled ${res.display_name} (${res.staff_code}) with encrypted 3-angle embeddings.`);
      await loadRecognitionData();
    } else {
      setStaffList((prev) => [
        ...prev,
        {
          id: Date.now(),
          staff_code: `STF-000${prev.length + 1}`,
          display_name: staffName,
          role_title: staffRole,
          entry_events: 0,
          exit_events: 0,
          visitor_count_contribution: 0,
          enrolled_angles: 3,
          consent_granted: consentChecked,
          is_active: true,
          is_demo: true,
        },
      ]);
      setFeedback(`Enrolled ${staffName} in demo mode (visitor count contribution = 0).`);
    }
    setStaffName('');
    setAngleImages({});
    setEnrollOpen(false);
  };

  const handleWithdrawConsent = async (subjectCode: string) => {
    if (backendMode === 'api') {
      const res = await backendApi.withdrawConsent(subjectCode);
      setFeedback(
        `Consent withdrawn for ${res.subject_code}. Deleted ${res.deleted_embeddings} encrypted face embedding(s).`
      );
      await loadRecognitionData();
    } else {
      setVisitors((prev) =>
        prev.map((v) =>
          v.visitor_code === subjectCode ? { ...v, consent_granted: false } : v
        )
      );
      setFeedback(`Demo consent withdrawn and embeddings cleared for ${subjectCode}.`);
    }
  };

  const handleReclassify = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reclassifyEventId) return;
    if (backendMode === 'api') {
      await backendApi.reclassifyDetection(reclassifyEventId, {
        new_classification: 'staff',
        staff_code: reclassifyStaffCode,
        reason: 'Manager corrected staff classification via dashboard',
      });
      setFeedback(`Event #${reclassifyEventId} reclassified as staff (${reclassifyStaffCode}).`);
      await loadRecognitionData();
    } else {
      setFeedback(`Demo event #${reclassifyEventId} marked as staff (${reclassifyStaffCode}).`);
    }
    setReclassifyEventId(null);
  };

  const handleRetentionPurge = async () => {
    if (backendMode === 'api') {
      const res = await backendApi.purgeExpiredEmbeddings();
      setFeedback(`Retention purge completed: removed ${res.purged_expired_embeddings} expired embedding(s).`);
    }
  };

  return (
    <div className="space-y-6">
      {/* Privacy & Architecture Banner */}
      <div className="rounded-xl bg-white border border-slate-200 p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex items-start sm:items-center gap-2.5 text-xs text-slate-600">
          <Lock className="w-4 h-4 text-[#2E8B57] shrink-0 mt-0.5 sm:mt-0" />
          <span>
            <strong className="text-[#0B3B60]">Biometric Privacy Guardrails:</strong> Visitor profiles use pseudonymous IDs (<span className="font-mono">VIS-xxxx</span>) with encrypted embeddings, anonymous counting fallback for non-consenting visitors, and strict staff exclusion.
          </span>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <span className="inline-flex items-center rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-700">
            Privacy-First AI
          </span>
          <button
            type="button"
            onClick={loadRecognitionData}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {feedback && (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-2.5 text-xs text-emerald-900 flex items-center justify-between">
          <span>{feedback}</span>
          <button
            type="button"
            onClick={() => setFeedback(null)}
            className="font-semibold underline ml-4"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Sub-navigation Tabs for Visitor / Staff / Recognition Accuracy Dashboards */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl bg-slate-200/70 p-1 border border-slate-200">
          {(
            [
              { key: 'visitors', label: 'Visitor Dashboard', icon: Users },
              { key: 'staff', label: 'Staff Dashboard', icon: UserCheck },
              { key: 'accuracy', label: 'Recognition Accuracy', icon: ScanFace },
            ] as const
          ).map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => setActiveTab(t.key)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                activeTab === t.key
                  ? 'bg-white text-[#0B3B60] shadow-2xs'
                  : 'text-slate-600 hover:text-[#0B3B60]'
              }`}
            >
              <t.icon className="w-3.5 h-3.5" />
              <span>{t.label}</span>
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setRematchOpen(true);
              setRematchError(null);
            }}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-[#1A6B8E] text-[#0B3B60] bg-white hover:bg-slate-50 text-xs font-semibold"
          >
            <Search className="w-4 h-4 text-[#1A6B8E]" />
            <span>Rematch Visitor Image</span>
          </button>
          <button
            type="button"
            onClick={() => setEnrollOpen(true)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0B3B60] hover:bg-[#082C48] text-white text-xs font-semibold"
          >
            <UserPlus className="w-4 h-4" />
            <span>Enroll Staff Biometrics</span>
          </button>
        </div>
      </div>

      {/* SECTION 1: VISITOR DASHBOARD */}
      {activeTab === 'visitors' && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-6 gap-4">
            {[
              { label: 'Unique Visitors', val: summary.visitor_dashboard.unique_visitors, sub: 'Pseudonymous IDs' },
              { label: 'First-Time Visitors', val: summary.visitor_dashboard.first_time_visitors, sub: 'New VIS profiles' },
              { label: 'Returning Visitors', val: summary.visitor_dashboard.returning_visitors, sub: 'Repeat detections' },
              { label: 'Total Visits', val: summary.visitor_dashboard.total_visits, sub: `${summary.visitor_dashboard.total_entry_events} entries / ${summary.visitor_dashboard.total_exit_events} exits` },
              { label: 'Repeat Visitor %', val: `${summary.visitor_dashboard.repeat_visitor_percentage}%`, sub: 'Returning share' },
              { label: 'Repeat Frequency', val: `${summary.visitor_dashboard.repeat_visit_frequency}x`, sub: 'Avg visits / visitor' },
            ].map((k) => (
              <div key={k.label} className="rounded-xl bg-white border border-slate-200 p-4">
                <p className="text-xs text-slate-500">{k.label}</p>
                <p className="mt-1.5 text-2xl font-bold text-[#0B3B60] tabular-nums">{k.val}</p>
                <p className="text-[11px] text-slate-400 mt-1">{k.sub}</p>
              </div>
            ))}
          </div>

          {pendingMatches.length > 0 && (
            <div className="rounded-xl bg-amber-50/70 border border-amber-200 overflow-hidden">
              <div className="px-6 py-3.5 border-b border-amber-200 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-700" />
                  <h3 className="text-sm font-bold text-[#0B3B60]">
                    Pending Identity Verification ({pendingMatches.length})
                  </h3>
                </div>
                <span className="text-[11px] text-amber-900 font-medium">
                  Uncertain / similar-looking matches held for admin review (no auto-merge)
                </span>
              </div>
              <div className="divide-y divide-amber-200/70">
                {pendingMatches.map((pm) => (
                  <div
                    key={pm.id}
                    className="px-6 py-3 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs bg-white/70"
                  >
                    <div>
                      <p className="font-semibold text-[#0B3B60]">
                        Candidate:{' '}
                        <span className="font-mono">{pm.candidate_visitor_code || 'Unassigned'}</span>{' '}
                        <span className="text-slate-500 font-normal">
                          (score {(pm.confidence_score * 100).toFixed(1)}% vs threshold{' '}
                          {(pm.threshold_used * 100).toFixed(0)}%)
                        </span>
                      </p>
                      <p className="text-[11px] text-slate-500 mt-0.5">{pm.reason}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {pm.candidate_visitor_code && (
                        <button
                          type="button"
                          onClick={() =>
                            handleResolvePendingMatch(pm.id, 'confirm_existing', pm.candidate_visitor_code || undefined)
                          }
                          className="px-2.5 py-1 rounded-lg bg-[#2E8B57] text-white font-semibold text-[11px]"
                        >
                          Confirm {pm.candidate_visitor_code}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleResolvePendingMatch(pm.id, 'create_new')}
                        className="px-2.5 py-1 rounded-lg bg-[#0B3B60] text-white font-semibold text-[11px]"
                      >
                        Create New VIS ID
                      </button>
                      <button
                        type="button"
                        onClick={() => handleResolvePendingMatch(pm.id, 'reject')}
                        className="px-2.5 py-1 rounded-lg border border-slate-300 text-slate-700 font-semibold text-[11px]"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="rounded-xl bg-white border border-slate-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-[#0B3B60]">
                  Pseudonymous Visitor Profiles (No Names Stored)
                </h2>
                <p className="text-xs text-slate-500">
                  Returning visits update visit counts without inflating unique visitor count.
                </p>
              </div>
              <span className="text-[11px] font-medium text-slate-600 bg-slate-100 rounded px-2 py-0.5">
                Pseudonymous IDs
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 px-5">Visitor ID</th>
                    <th className="py-3 px-5">Classification</th>
                    <th className="py-3 px-5">Total Visits</th>
                    <th className="py-3 px-5">Captured Image</th>
                    <th className="py-3 px-5">Biometric Consent</th>
                    <th className="py-3 px-5">Last Seen</th>
                    <th className="py-3 px-5 text-right">Privacy Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {visitors.map((v) => (
                    <tr key={v.id} className="hover:bg-slate-50/70">
                      <td className="py-3.5 px-5 font-mono font-bold text-[#0B3B60]">
                        {v.visitor_code}
                      </td>
                      <td className="py-3.5 px-5">
                        <span
                          className={`inline-flex rounded-md px-2 py-0.5 text-[11px] font-semibold border ${
                            v.is_returning
                              ? 'bg-emerald-50 text-[#2E8B57] border-emerald-200'
                              : 'bg-slate-100 text-[#0B3B60] border-slate-200'
                          }`}
                        >
                          {v.is_returning ? 'Returning Visitor' : 'First-Time Visitor'}
                        </span>
                      </td>
                      <td className="py-3.5 px-5 font-semibold tabular-nums">{v.visit_count}</td>
                      <td className="py-3.5 px-5">
                        {v.photo_status === 'active' ? (
                          <button
                            type="button"
                            onClick={() => openVisitorPhotoModal(v)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 text-[#0B3B60] text-[11px] font-semibold"
                          >
                            <ImageIcon className="w-3.5 h-3.5 text-[#1A6B8E]" />
                            <span>
                              View Photos ({v.active_photo_count ?? 1})
                            </span>
                          </button>
                        ) : (
                          <span className="text-[11px] text-slate-400">
                            {v.photo_status === 'deleted' ? 'Expired / Deleted' : 'No Photo'}
                          </span>
                        )}
                      </td>
                      <td className="py-3.5 px-5">
                        <span
                          className={`inline-flex rounded-md px-2 py-0.5 text-[11px] font-medium ${
                            v.consent_granted
                              ? 'bg-emerald-50 text-[#2E8B57]'
                              : 'bg-amber-50 text-amber-800'
                          }`}
                        >
                          {v.consent_granted ? 'Consented (Encrypted)' : 'Withdrawn / Anonymous'}
                        </span>
                      </td>
                      <td className="py-3.5 px-5 font-mono text-slate-500">
                        {new Date(v.last_seen_at).toLocaleString()}
                      </td>
                      <td className="py-3.5 px-5 text-right">
                        {v.consent_granted && (
                          <button
                            type="button"
                            onClick={() => handleWithdrawConsent(v.visitor_code)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 text-[11px] font-semibold"
                          >
                            <Trash2 className="w-3 h-3" />
                            <span>Withdraw &amp; Delete</span>
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Visitor Visit History */}
          {pendingMatches.length > 0 && (
            <div className="rounded-xl bg-amber-50/70 border border-amber-200 overflow-hidden">
              <div className="px-6 py-3.5 border-b border-amber-200 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-700" />
                  <h3 className="text-sm font-bold text-[#0B3B60]">
                    Pending Identity Verification ({pendingMatches.length})
                  </h3>
                </div>
                <span className="text-[11px] text-amber-900 font-medium">
                  Uncertain / similar-looking matches held for admin review (no auto-merge)
                </span>
              </div>
              <div className="divide-y divide-amber-200/70">
                {pendingMatches.map((pm) => (
                  <div
                    key={pm.id}
                    className="px-6 py-3 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs bg-white/70"
                  >
                    <div>
                      <p className="font-semibold text-[#0B3B60]">
                        Candidate:{' '}
                        <span className="font-mono">{pm.candidate_visitor_code || 'Unassigned'}</span>{' '}
                        <span className="text-slate-500 font-normal">
                          (score {(pm.confidence_score * 100).toFixed(1)}% vs threshold{' '}
                          {(pm.threshold_used * 100).toFixed(0)}%)
                        </span>
                      </p>
                      <p className="text-[11px] text-slate-500 mt-0.5">{pm.reason}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {pm.candidate_visitor_code && (
                        <button
                          type="button"
                          onClick={() =>
                            handleResolvePendingMatch(pm.id, 'confirm_existing', pm.candidate_visitor_code || undefined)
                          }
                          className="px-2.5 py-1 rounded-lg bg-[#2E8B57] text-white font-semibold text-[11px]"
                        >
                          Confirm {pm.candidate_visitor_code}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleResolvePendingMatch(pm.id, 'create_new')}
                        className="px-2.5 py-1 rounded-lg bg-[#0B3B60] text-white font-semibold text-[11px]"
                      >
                        Create New VIS ID
                      </button>
                      <button
                        type="button"
                        onClick={() => handleResolvePendingMatch(pm.id, 'reject')}
                        className="px-2.5 py-1 rounded-lg border border-slate-300 text-slate-700 font-semibold text-[11px]"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="rounded-xl bg-white border border-slate-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-[#0B3B60]">
                  Visitor Visit History (Consented Pseudonymous Records)
                </h3>
                <p className="text-xs text-slate-500">
                  Separate entry and exit timestamps associated with pseudonymous VIS IDs.
                </p>
              </div>
              <span className="text-[11px] font-medium text-slate-600 bg-slate-100 rounded px-2 py-0.5">
                Entry &amp; Exit Log
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 px-5">Visitor ID</th>
                    <th className="py-3 px-5">Visit Type</th>
                    <th className="py-3 px-5">Entered At</th>
                    <th className="py-3 px-5">Exited At</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {summary.visitor_dashboard.visit_history.map((vh) => (
                    <tr key={vh.id} className="hover:bg-slate-50/70">
                      <td className="py-3 px-5 font-mono font-bold text-[#0B3B60]">
                        {vh.visitor_code}
                      </td>
                      <td className="py-3 px-5">
                        <span
                          className={`inline-flex rounded-md px-2 py-0.5 text-[11px] font-semibold ${
                            vh.visit_type === 'returning'
                              ? 'bg-emerald-50 text-[#2E8B57]'
                              : 'bg-slate-100 text-[#0B3B60]'
                          }`}
                        >
                          {vh.visit_type === 'returning' ? 'Returning' : 'First-Time'}
                        </span>
                      </td>
                      <td className="py-3 px-5 font-mono text-slate-600">
                        {new Date(vh.entered_at).toLocaleString()}
                      </td>
                      <td className="py-3 px-5 font-mono text-slate-500">
                        {vh.exited_at ? new Date(vh.exited_at).toLocaleString() : 'Still Inside / Active'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* SECTION 2: STAFF DASHBOARD */}
      {activeTab === 'staff' && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="rounded-xl bg-white border border-slate-200 p-4">
              <p className="text-xs text-slate-500">Total Registered Staff</p>
              <p className="mt-1.5 text-2xl font-bold text-[#0B3B60] tabular-nums">
                {summary.staff_dashboard.total_registered_staff}
              </p>
            </div>
            <div className="rounded-xl bg-white border border-slate-200 p-4">
              <p className="text-xs text-slate-500">Staff Entry Events</p>
              <p className="mt-1.5 text-2xl font-bold text-[#1A6B8E] tabular-nums">
                {summary.staff_dashboard.staff_entry_events}
              </p>
            </div>
            <div className="rounded-xl bg-white border border-slate-200 p-4">
              <p className="text-xs text-slate-500">Staff Exit Events</p>
              <p className="mt-1.5 text-2xl font-bold text-[#0B3B60] tabular-nums">
                {summary.staff_dashboard.staff_exit_events}
              </p>
            </div>
            <div className="rounded-xl bg-[#0B3B60] text-white p-4">
              <p className="text-xs text-slate-200">Visitor Count Contribution</p>
              <p className="mt-1.5 text-2xl font-bold tabular-nums">
                {summary.staff_dashboard.staff_visitor_contribution}
              </p>
              <p className="text-[11px] text-emerald-300 mt-0.5">
                Staff excluded from visitor KPIs
              </p>
            </div>
          </div>

          {/* Enrolled Staff List */}
          {pendingMatches.length > 0 && (
            <div className="rounded-xl bg-amber-50/70 border border-amber-200 overflow-hidden">
              <div className="px-6 py-3.5 border-b border-amber-200 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-700" />
                  <h3 className="text-sm font-bold text-[#0B3B60]">
                    Pending Identity Verification ({pendingMatches.length})
                  </h3>
                </div>
                <span className="text-[11px] text-amber-900 font-medium">
                  Uncertain / similar-looking matches held for admin review (no auto-merge)
                </span>
              </div>
              <div className="divide-y divide-amber-200/70">
                {pendingMatches.map((pm) => (
                  <div
                    key={pm.id}
                    className="px-6 py-3 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs bg-white/70"
                  >
                    <div>
                      <p className="font-semibold text-[#0B3B60]">
                        Candidate:{' '}
                        <span className="font-mono">{pm.candidate_visitor_code || 'Unassigned'}</span>{' '}
                        <span className="text-slate-500 font-normal">
                          (score {(pm.confidence_score * 100).toFixed(1)}% vs threshold{' '}
                          {(pm.threshold_used * 100).toFixed(0)}%)
                        </span>
                      </p>
                      <p className="text-[11px] text-slate-500 mt-0.5">{pm.reason}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {pm.candidate_visitor_code && (
                        <button
                          type="button"
                          onClick={() =>
                            handleResolvePendingMatch(pm.id, 'confirm_existing', pm.candidate_visitor_code || undefined)
                          }
                          className="px-2.5 py-1 rounded-lg bg-[#2E8B57] text-white font-semibold text-[11px]"
                        >
                          Confirm {pm.candidate_visitor_code}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleResolvePendingMatch(pm.id, 'create_new')}
                        className="px-2.5 py-1 rounded-lg bg-[#0B3B60] text-white font-semibold text-[11px]"
                      >
                        Create New VIS ID
                      </button>
                      <button
                        type="button"
                        onClick={() => handleResolvePendingMatch(pm.id, 'reject')}
                        className="px-2.5 py-1 rounded-lg border border-slate-300 text-slate-700 font-semibold text-[11px]"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="rounded-xl bg-white border border-slate-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
              <h2 className="text-sm font-bold text-[#0B3B60]">Enrolled Staff Recognition Profiles</h2>
              <span className="text-[11px] font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 rounded px-2 py-0.5">
                0 Visitor Contribution
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 px-5">Staff ID</th>
                    <th className="py-3 px-5">Name &amp; Role</th>
                    <th className="py-3 px-5">Entries / Exits</th>
                    <th className="py-3 px-5">Visitor Contribution</th>
                    <th className="py-3 px-5">Enrolled Angles</th>
                    <th className="py-3 px-5 text-right">Consent</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {staffList.map((s) => (
                    <tr key={s.id} className="hover:bg-slate-50/70">
                      <td className="py-3.5 px-5 font-mono font-bold text-[#0B3B60]">
                        {s.staff_code}
                      </td>
                      <td className="py-3.5 px-5">
                        <p className="font-semibold text-[#0B3B60]">{s.display_name}</p>
                        <p className="text-[11px] text-slate-500">{s.role_title}</p>
                      </td>
                      <td className="py-3.5 px-5 font-semibold tabular-nums">
                        {s.entry_events} entries / {s.exit_events} exits
                      </td>
                      <td className="py-3.5 px-5 font-bold text-[#2E8B57] tabular-nums">
                        {s.visitor_count_contribution}
                      </td>
                      <td className="py-3.5 px-5">{s.enrolled_angles} angle(s)</td>
                      <td className="py-3.5 px-5 text-right">
                        {s.consent_granted ? (
                          <button
                            type="button"
                            onClick={() => handleWithdrawConsent(s.staff_code)}
                            className="text-[11px] font-semibold text-rose-700 hover:underline"
                          >
                            Withdraw Consent
                          </button>
                        ) : (
                          <span className="text-slate-400">Withdrawn</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Staff Attendance History */}
          {pendingMatches.length > 0 && (
            <div className="rounded-xl bg-amber-50/70 border border-amber-200 overflow-hidden">
              <div className="px-6 py-3.5 border-b border-amber-200 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-700" />
                  <h3 className="text-sm font-bold text-[#0B3B60]">
                    Pending Identity Verification ({pendingMatches.length})
                  </h3>
                </div>
                <span className="text-[11px] text-amber-900 font-medium">
                  Uncertain / similar-looking matches held for admin review (no auto-merge)
                </span>
              </div>
              <div className="divide-y divide-amber-200/70">
                {pendingMatches.map((pm) => (
                  <div
                    key={pm.id}
                    className="px-6 py-3 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs bg-white/70"
                  >
                    <div>
                      <p className="font-semibold text-[#0B3B60]">
                        Candidate:{' '}
                        <span className="font-mono">{pm.candidate_visitor_code || 'Unassigned'}</span>{' '}
                        <span className="text-slate-500 font-normal">
                          (score {(pm.confidence_score * 100).toFixed(1)}% vs threshold{' '}
                          {(pm.threshold_used * 100).toFixed(0)}%)
                        </span>
                      </p>
                      <p className="text-[11px] text-slate-500 mt-0.5">{pm.reason}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {pm.candidate_visitor_code && (
                        <button
                          type="button"
                          onClick={() =>
                            handleResolvePendingMatch(pm.id, 'confirm_existing', pm.candidate_visitor_code || undefined)
                          }
                          className="px-2.5 py-1 rounded-lg bg-[#2E8B57] text-white font-semibold text-[11px]"
                        >
                          Confirm {pm.candidate_visitor_code}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleResolvePendingMatch(pm.id, 'create_new')}
                        className="px-2.5 py-1 rounded-lg bg-[#0B3B60] text-white font-semibold text-[11px]"
                      >
                        Create New VIS ID
                      </button>
                      <button
                        type="button"
                        onClick={() => handleResolvePendingMatch(pm.id, 'reject')}
                        className="px-2.5 py-1 rounded-lg border border-slate-300 text-slate-700 font-semibold text-[11px]"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="rounded-xl bg-white border border-slate-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100">
              <h3 className="text-sm font-bold text-[#0B3B60]">Staff Attendance History</h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 px-5">Staff ID</th>
                    <th className="py-3 px-5">Name</th>
                    <th className="py-3 px-5">Event</th>
                    <th className="py-3 px-5">Confidence</th>
                    <th className="py-3 px-5">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {summary.staff_dashboard.attendance_history.map((att) => (
                    <tr key={att.id} className="hover:bg-slate-50/70">
                      <td className="py-3 px-5 font-mono font-semibold text-[#0B3B60]">
                        {att.staff_code}
                      </td>
                      <td className="py-3 px-5">{att.display_name}</td>
                      <td className="py-3 px-5 uppercase font-semibold text-[#1A6B8E]">
                        {att.event_type}
                      </td>
                      <td className="py-3 px-5 tabular-nums">
                        {Math.round(att.confidence_score * 100)}%
                      </td>
                      <td className="py-3 px-5 font-mono text-slate-500">
                        {new Date(att.occurred_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* SECTION 3: RECOGNITION ACCURACY & MANAGER REVIEW */}
      {activeTab === 'accuracy' && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="rounded-xl bg-white border border-slate-200 p-4">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Successful Matches</span>
                <ShieldCheck className="w-4 h-4 text-[#2E8B57]" />
              </div>
              <p className="mt-2 text-2xl font-bold text-[#0B3B60] tabular-nums">
                {summary.recognition_dashboard.successful_matches}
              </p>
            </div>
            <div className="rounded-xl bg-white border border-slate-200 p-4">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Unmatched Detections</span>
                <Users className="w-4 h-4 text-[#1A6B8E]" />
              </div>
              <p className="mt-2 text-2xl font-bold text-[#0B3B60] tabular-nums">
                {summary.recognition_dashboard.unmatched_detections}
              </p>
            </div>
            <div className="rounded-xl bg-white border border-slate-200 p-4">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Low-Confidence Matches</span>
                <AlertTriangle className="w-4 h-4 text-amber-600" />
              </div>
              <p className="mt-2 text-2xl font-bold text-amber-800 tabular-nums">
                {summary.recognition_dashboard.low_confidence_matches}
              </p>
            </div>
            <div className="rounded-xl bg-white border border-slate-200 p-4">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>Recognition Errors</span>
                <AlertTriangle className="w-4 h-4 text-rose-600" />
              </div>
              <p className="mt-2 text-2xl font-bold text-rose-700 tabular-nums">
                {summary.recognition_dashboard.recognition_errors}
              </p>
            </div>
          </div>

          {/* Recognition Logs */}
          {pendingMatches.length > 0 && (
            <div className="rounded-xl bg-amber-50/70 border border-amber-200 overflow-hidden">
              <div className="px-6 py-3.5 border-b border-amber-200 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-700" />
                  <h3 className="text-sm font-bold text-[#0B3B60]">
                    Pending Identity Verification ({pendingMatches.length})
                  </h3>
                </div>
                <span className="text-[11px] text-amber-900 font-medium">
                  Uncertain / similar-looking matches held for admin review (no auto-merge)
                </span>
              </div>
              <div className="divide-y divide-amber-200/70">
                {pendingMatches.map((pm) => (
                  <div
                    key={pm.id}
                    className="px-6 py-3 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs bg-white/70"
                  >
                    <div>
                      <p className="font-semibold text-[#0B3B60]">
                        Candidate:{' '}
                        <span className="font-mono">{pm.candidate_visitor_code || 'Unassigned'}</span>{' '}
                        <span className="text-slate-500 font-normal">
                          (score {(pm.confidence_score * 100).toFixed(1)}% vs threshold{' '}
                          {(pm.threshold_used * 100).toFixed(0)}%)
                        </span>
                      </p>
                      <p className="text-[11px] text-slate-500 mt-0.5">{pm.reason}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {pm.candidate_visitor_code && (
                        <button
                          type="button"
                          onClick={() =>
                            handleResolvePendingMatch(pm.id, 'confirm_existing', pm.candidate_visitor_code || undefined)
                          }
                          className="px-2.5 py-1 rounded-lg bg-[#2E8B57] text-white font-semibold text-[11px]"
                        >
                          Confirm {pm.candidate_visitor_code}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleResolvePendingMatch(pm.id, 'create_new')}
                        className="px-2.5 py-1 rounded-lg bg-[#0B3B60] text-white font-semibold text-[11px]"
                      >
                        Create New VIS ID
                      </button>
                      <button
                        type="button"
                        onClick={() => handleResolvePendingMatch(pm.id, 'reject')}
                        className="px-2.5 py-1 rounded-lg border border-slate-300 text-slate-700 font-semibold text-[11px]"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="rounded-xl bg-white border border-slate-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
              <h2 className="text-sm font-bold text-[#0B3B60]">Recognition Threshold &amp; Match Logs</h2>
              <span className="text-[11px] font-medium text-slate-600 bg-slate-100 rounded px-2 py-0.5">
                Confidence Gated
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 px-5">Track ID</th>
                    <th className="py-3 px-5">Outcome</th>
                    <th className="py-3 px-5">Confidence / Threshold</th>
                    <th className="py-3 px-5">Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {summary.recognition_dashboard.recent_logs.map((log) => (
                    <tr key={log.id} className="hover:bg-slate-50/70">
                      <td className="py-3 px-5 font-mono font-semibold text-[#0B3B60]">
                        {log.track_id}
                      </td>
                      <td className="py-3 px-5 font-semibold">{log.outcome}</td>
                      <td className="py-3 px-5 tabular-nums">
                        {Math.round(log.confidence_score * 100)}% / {Math.round(log.threshold_used * 100)}%
                      </td>
                      <td className="py-3 px-5 text-slate-600">{log.reason || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Manager Reclassification Table */}
          {pendingMatches.length > 0 && (
            <div className="rounded-xl bg-amber-50/70 border border-amber-200 overflow-hidden">
              <div className="px-6 py-3.5 border-b border-amber-200 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-700" />
                  <h3 className="text-sm font-bold text-[#0B3B60]">
                    Pending Identity Verification ({pendingMatches.length})
                  </h3>
                </div>
                <span className="text-[11px] text-amber-900 font-medium">
                  Uncertain / similar-looking matches held for admin review (no auto-merge)
                </span>
              </div>
              <div className="divide-y divide-amber-200/70">
                {pendingMatches.map((pm) => (
                  <div
                    key={pm.id}
                    className="px-6 py-3 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs bg-white/70"
                  >
                    <div>
                      <p className="font-semibold text-[#0B3B60]">
                        Candidate:{' '}
                        <span className="font-mono">{pm.candidate_visitor_code || 'Unassigned'}</span>{' '}
                        <span className="text-slate-500 font-normal">
                          (score {(pm.confidence_score * 100).toFixed(1)}% vs threshold{' '}
                          {(pm.threshold_used * 100).toFixed(0)}%)
                        </span>
                      </p>
                      <p className="text-[11px] text-slate-500 mt-0.5">{pm.reason}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {pm.candidate_visitor_code && (
                        <button
                          type="button"
                          onClick={() =>
                            handleResolvePendingMatch(pm.id, 'confirm_existing', pm.candidate_visitor_code || undefined)
                          }
                          className="px-2.5 py-1 rounded-lg bg-[#2E8B57] text-white font-semibold text-[11px]"
                        >
                          Confirm {pm.candidate_visitor_code}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleResolvePendingMatch(pm.id, 'create_new')}
                        className="px-2.5 py-1 rounded-lg bg-[#0B3B60] text-white font-semibold text-[11px]"
                      >
                        Create New VIS ID
                      </button>
                      <button
                        type="button"
                        onClick={() => handleResolvePendingMatch(pm.id, 'reject')}
                        className="px-2.5 py-1 rounded-lg border border-slate-300 text-slate-700 font-semibold text-[11px]"
                      >
                        Reject
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="rounded-xl bg-white border border-slate-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100">
              <h3 className="text-sm font-bold text-[#0B3B60]">
                Detection Event Review (Correct Misclassified Staff)
              </h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    <th className="py-3 px-5">Event ID</th>
                    <th className="py-3 px-5">Track</th>
                    <th className="py-3 px-5">Direction</th>
                    <th className="py-3 px-5">Classification</th>
                    <th className="py-3 px-5 text-right">Manager Correction</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {summary.recent_detections.map((ev) => (
                    <tr key={ev.id} className="hover:bg-slate-50/70">
                      <td className="py-3 px-5 font-mono">#{ev.id}</td>
                      <td className="py-3 px-5 font-mono text-slate-600">{ev.track_id}</td>
                      <td className="py-3 px-5 uppercase">{ev.direction}</td>
                      <td className="py-3 px-5 font-semibold text-[#0B3B60]">
                        {ev.classification}
                      </td>
                      <td className="py-3 px-5 text-right">
                        {ev.classification !== 'staff' && (
                          <button
                            type="button"
                            onClick={() => setReclassifyEventId(ev.id)}
                            className="px-2.5 py-1 rounded-lg border border-slate-200 hover:bg-slate-50 text-[11px] font-semibold text-[#0B3B60]"
                          >
                            Mark as Staff
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Privacy & Retention Policy Card */}
          <div className="rounded-xl bg-white border border-slate-200 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="space-y-1">
              <h3 className="text-sm font-bold text-[#0B3B60]">
                Biometric Retention &amp; Camera Notice Policy
              </h3>
              <p className="text-xs text-slate-600">
                Embeddings are Fernet-encrypted at rest • Default visitor retention:{' '}
                <span className="font-semibold text-[#0B3B60]">
                  {summary.privacy_policy.default_visitor_retention_days} days
                </span>{' '}
                • Anonymous counting mode available for non-consenting visitors.
              </p>
            </div>
            <button
              type="button"
              onClick={handleRetentionPurge}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 hover:bg-slate-50 text-xs font-semibold text-[#0B3B60] shrink-0"
            >
              <Trash2 className="w-3.5 h-3.5 text-rose-600" />
              <span>Purge Expired Biometrics</span>
            </button>
          </div>
        </div>
      )}

      {/* Enroll Staff Biometrics Modal */}
      <Modal
        open={enrollOpen}
        onClose={() => setEnrollOpen(false)}
        title="Enroll Staff for Camera Recognition"
        subtitle="Upload 3 angle pictures with explicit consent. Embeddings are Fernet-encrypted."
        maxWidthClass="max-w-xl"
      >
        <form onSubmit={handleEnrollStaff} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Staff Name
              </label>
              <input
                type="text"
                required
                value={staffName}
                onChange={(e) => setStaffName(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Role Title
              </label>
              <input
                type="text"
                required
                value={staffRole}
                onChange={(e) => setStaffRole(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 outline-none"
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3">
            {(['front', 'left', 'right'] as const).map((angle) => {
              const url = angleImages[angle];
              return (
                <div
                  key={angle}
                  className="rounded-lg border border-dashed border-slate-300 bg-[#F8FAFC] p-2.5 text-center"
                >
                  {url ? (
                    <div className="relative h-24 rounded overflow-hidden">
                      <img src={url} alt={angle} className="w-full h-full object-cover" />
                      <button
                        type="button"
                        onClick={() =>
                          setAngleImages((prev) => {
                            const copy = { ...prev };
                            delete copy[angle];
                            return copy;
                          })
                        }
                        className="absolute top-1 right-1 p-1 rounded-full bg-white text-slate-700"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </div>
                  ) : (
                    <label className="h-24 flex flex-col items-center justify-center cursor-pointer">
                      <Upload className="w-4 h-4 text-[#1A6B8E] mb-1" />
                      <span className="text-xs font-semibold capitalize text-[#0B3B60]">
                        {angle} Angle
                      </span>
                      <input
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={(e) => handleAngleUpload(angle, e.target.files?.[0] || null)}
                      />
                    </label>
                  )}
                </div>
              );
            })}
          </div>

          <label className="flex items-start gap-2 text-xs text-slate-600 cursor-pointer">
            <input
              type="checkbox"
              required
              checked={consentChecked}
              onChange={(e) => setConsentChecked(e.target.checked)}
              className="mt-0.5"
            />
            <span>
              I confirm explicit staff consent has been recorded to store encrypted biometric face embeddings solely for excluding staff from visitor counts and recording attendance.
            </span>
          </label>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setEnrollOpen(false)}
              className="px-4 py-2 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-lg bg-[#0B3B60] text-white text-xs font-semibold"
            >
              Enroll Staff Profile
            </button>
          </div>
        </form>
      </Modal>

      {/* Reclassify Event Modal */}
      <Modal
        open={reclassifyEventId !== null}
        onClose={() => setReclassifyEventId(null)}
        title={`Reclassify Detection #${reclassifyEventId || ''}`}
        subtitle="Correct misclassified staff event and exclude from visitor count."
      >
        <form onSubmit={handleReclassify} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Assign to Staff Member
            </label>
            <select
              value={reclassifyStaffCode}
              onChange={(e) => setReclassifyStaffCode(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 bg-white outline-none"
            >
              {staffList.map((s) => (
                <option key={s.staff_code} value={s.staff_code}>
                  {s.staff_code} — {s.display_name}
                </option>
              ))}
            </select>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setReclassifyEventId(null)}
              className="px-4 py-2 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-lg bg-[#0B3B60] text-white text-xs font-semibold"
            >
              Confirm Reclassification
            </button>
          </div>
        </form>
      </Modal>

      {/* Visitor Saved Photo Modal */}
      <Modal
        open={photoPreviewVisitor !== null}
        onClose={closeVisitorPhotoModal}
        title={`Captured Visitor Photo — ${photoPreviewVisitor?.visitor_code || ''}`}
        subtitle="Fernet-encrypted ephemeral visitor capture (auto-purged after 7 days)."
      >
        <div className="space-y-4">
          {photoPreviewError ? (
            <div className="rounded-lg bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700">
              {photoPreviewError}
            </div>
          ) : photoPreviewUrl ? (
            <div className="rounded-xl overflow-hidden border border-slate-200 bg-slate-900 flex items-center justify-center max-h-80">
              <img
                src={photoPreviewUrl}
                alt={photoPreviewVisitor?.visitor_code || 'Visitor capture'}
                className="max-h-80 object-contain"
              />
            </div>
          ) : (
            <div className="h-40 flex items-center justify-center text-xs text-slate-500">
              Decrypting captured image...
            </div>
          )}
          {visitorPhotoRecords.length > 0 && (
            <div className="space-y-2">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                All Visit Photos Under {photoPreviewVisitor?.visitor_code} ({visitorPhotoRecords.length})
              </p>
              <div className="grid grid-cols-3 gap-2 max-h-44 overflow-y-auto">
                {visitorPhotoRecords.map((p) => (
                  <div key={p.id} className="rounded-lg border border-slate-200 p-1.5 bg-slate-50 text-[10px]">
                    {p.url ? (
                      <img src={p.url} alt={`Photo ${p.id}`} className="w-full h-16 object-cover rounded mb-1" />
                    ) : (
                      <div className="w-full h-16 rounded bg-slate-200 flex items-center justify-center text-slate-500 mb-1">
                        {p.status}
                      </div>
                    )}
                    <p className="font-mono text-slate-700 truncate">
                      {new Date(p.captured_at).toLocaleDateString()}
                    </p>
                    <p className="text-slate-500">
                      Q:{(p.quality_score * 100).toFixed(0)}% • L:{(p.liveness_score * 100).toFixed(0)}%
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}
          <div className="flex flex-wrap justify-between gap-2 text-[11px] text-slate-500">
            <span>
              Captured:{' '}
              {photoPreviewVisitor?.photo_captured_at
                ? new Date(photoPreviewVisitor.photo_captured_at).toLocaleString()
                : '—'}
            </span>
            <span>
              Expires:{' '}
              {photoPreviewVisitor?.photo_expires_at
                ? new Date(photoPreviewVisitor.photo_expires_at).toLocaleString()
                : '7 days'}
            </span>
          </div>
          <div className="flex justify-end">
            <button
              type="button"
              onClick={closeVisitorPhotoModal}
              className="px-4 py-2 rounded-lg bg-[#0B3B60] text-white text-xs font-semibold"
            >
              Close
            </button>
          </div>
        </div>
      </Modal>

      {/* Rematch Visitor Image Modal */}
      <Modal
        open={rematchOpen}
        onClose={() => {
          if (rematchMatchedPhotoUrl) URL.revokeObjectURL(rematchMatchedPhotoUrl);
          setRematchMatchedPhotoUrl(null);
          setRematchOpen(false);
        }}
        title="Rematch Visitor Image"
        subtitle="Upload a captured visitor snapshot to rematch against active encrypted visitor embeddings."
      >
        <div className="space-y-4">
          <div className="rounded-xl border-2 border-dashed border-slate-200 bg-slate-50 p-4 text-center">
            {rematchProbeImg ? (
              <div className="space-y-2">
                <img
                  src={rematchProbeImg}
                  alt="Probe visitor"
                  className="mx-auto max-h-48 rounded-lg object-contain border border-slate-200"
                />
                <label className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#1A6B8E] cursor-pointer hover:underline">
                  <Upload className="w-3.5 h-3.5" />
                  <span>Choose a different image</span>
                  <input
                    type="file"
                    accept="image/*"
                    className="hidden"
                    onChange={(e) => handleRematchFileChange(e.target.files?.[0] || null)}
                  />
                </label>
              </div>
            ) : (
              <label className="flex flex-col items-center justify-center py-6 cursor-pointer">
                <Upload className="w-6 h-6 text-[#1A6B8E] mb-2" />
                <span className="text-xs font-semibold text-[#0B3B60]">
                  Upload Visitor Snapshot (JPEG / PNG)
                </span>
                <span className="text-[11px] text-slate-500 mt-1">
                  Extracts face/appearance embedding and compares against saved visitors
                </span>
                <input
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => handleRematchFileChange(e.target.files?.[0] || null)}
                />
              </label>
            )}
          </div>

          {rematchError && (
            <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 text-xs text-rose-700">
              {rematchError}
            </div>
          )}

          {rematchResult && (
            <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
              {rematchResult.matched && rematchResult.best_match ? (
                <div className="flex flex-col sm:flex-row gap-3 items-start sm:items-center justify-between">
                  <div className="space-y-1">
                    <span className="inline-flex rounded-md bg-emerald-50 border border-emerald-200 px-2 py-0.5 text-[11px] font-semibold text-[#2E8B57]">
                      Match Found
                    </span>
                    <p className="text-sm font-mono font-bold text-[#0B3B60]">
                      {rematchResult.best_match.visitor_code}
                    </p>
                    <p className="text-xs text-slate-600">
                      Confidence: <strong>{(rematchResult.best_match.confidence * 100).toFixed(1)}%</strong> • Visits:{' '}
                      <strong>{rematchResult.best_match.visit_count}</strong>
                    </p>
                  </div>
                  {rematchMatchedPhotoUrl && (
                    <img
                      src={rematchMatchedPhotoUrl}
                      alt={rematchResult.best_match.visitor_code}
                      className="h-24 w-24 rounded-lg object-cover border border-slate-200"
                    />
                  )}
                </div>
              ) : (
                <div className="text-xs text-slate-600">
                  <span className="inline-flex rounded-md bg-amber-50 border border-amber-200 px-2 py-0.5 text-[11px] font-semibold text-amber-800 mr-2">
                    No Confident Match
                  </span>
                  Searched {rematchResult.searched_visitors} saved visitor(s) (threshold{' '}
                  {(rematchResult.threshold_used * 100).toFixed(0)}%).
                </div>
              )}

              {rematchResult.candidates.length > 0 && (
                <div className="pt-2 border-t border-slate-100">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                    Top Similarity Scores
                  </p>
                  <div className="space-y-1">
                    {rematchResult.candidates.map((c) => (
                      <div key={c.visitor_code} className="flex items-center justify-between text-xs">
                        <span className="font-mono font-semibold text-[#0B3B60]">{c.visitor_code}</span>
                        <span className="tabular-nums text-slate-600">
                          {(c.confidence * 100).toFixed(1)}% ({c.visit_count} visits)
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                if (rematchMatchedPhotoUrl) URL.revokeObjectURL(rematchMatchedPhotoUrl);
                setRematchMatchedPhotoUrl(null);
                setRematchOpen(false);
              }}
              className="px-4 py-2 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700"
            >
              Close
            </button>
            <button
              type="button"
              disabled={!rematchProbeImg || rematchLoading || backendMode !== 'api'}
              onClick={handleRunRematch}
              className="px-4 py-2 rounded-lg bg-[#0B3B60] disabled:opacity-50 text-white text-xs font-semibold"
            >
              {rematchLoading ? 'Matching...' : 'Run Rematch'}
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
