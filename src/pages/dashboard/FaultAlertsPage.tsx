import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertOctagon,
  AlertTriangle,
  BedDouble,
  CalendarClock,
  Camera,
  CheckCircle2,
  ClipboardList,
  Download,
  Eye,
  Film,
  IndianRupee,
  Lock,
  Pause,
  Play,
  Plus,
  RefreshCw,
  ShieldAlert,
  Smartphone,
  Sparkles,
  UserX,
  Video,
} from 'lucide-react';
import { useAppContext } from '../../context/AppContext';
import {
  BackendBooking,
  BackendCameraZoneRule,
  BackendFaultAlert,
  BackendHospitalitySummary,
  BackendRoom,
  backendApi,
} from '../../services/apiClient';
import { formatINR } from '../../utils/format';
import { Modal } from '../../components/common/Modal';

type TabKey = 'alerts' | 'rooms_zones' | 'bookings';

const CASE_META: Record<
  BackendFaultAlert['case_type'],
  { label: string; badge: string; short: string; icon: typeof AlertTriangle }
> = {
  stay_duration_mismatch: {
    label: 'Case 1 • Stay Duration Mismatch',
    short: 'Stay Mismatch',
    badge: 'bg-amber-50 text-amber-800 border-amber-200',
    icon: CalendarClock,
  },
  price_tier_mismatch: {
    label: 'Case 2 • Room Tier / Price Mismatch',
    short: 'Price Mismatch',
    badge: 'bg-orange-50 text-orange-800 border-orange-200',
    icon: IndianRupee,
  },
  unregistered_guest: {
    label: 'Case 3 • Unregistered Guest',
    short: 'Unregistered',
    badge: 'bg-rose-50 text-rose-800 border-rose-200',
    icon: UserX,
  },
  restricted_intrusion: {
    label: 'Case 4 • Restricted Area Intrusion',
    short: 'Intrusion',
    badge: 'bg-red-50 text-red-800 border-red-200',
    icon: ShieldAlert,
  },
};

export function FaultAlertsPage() {
  const navigate = useNavigate();
  const { backendMode, selectedLocationId, locations, devices, liveRevision, refreshWorkspace } =
    useAppContext();

  const [activeTab, setActiveTab] = useState<TabKey>('alerts');
  const [summary, setSummary] = useState<BackendHospitalitySummary | null>(null);
  const [alerts, setAlerts] = useState<BackendFaultAlert[]>([]);
  const [rooms, setRooms] = useState<BackendRoom[]>([]);
  const [zoneRules, setZoneRules] = useState<BackendCameraZoneRule[]>([]);
  const [bookings, setBookings] = useState<BackendBooking[]>([]);

  const [caseFilter, setCaseFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [selectedAlertId, setSelectedAlertId] = useState<number | null>(null);
  const [selectedClipIdx, setSelectedClipIdx] = useState<number>(0);
  const [clipPlaying, setClipPlaying] = useState<boolean>(true);
  const [mobilePreviewAlert, setMobilePreviewAlert] = useState<BackendFaultAlert | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  // Forms
  const [roomForm, setRoomForm] = useState({
    locationId: '',
    roomNumber: '',
    roomTier: 'Standard',
    expectedNightlyRate: '2000',
  });
  const [zoneForm, setZoneForm] = useState({
    locationId: '',
    cameraId: '',
    zoneName: '',
    zoneType: 'restricted_staff_only' as 'reception' | 'corridor_room' | 'restricted_staff_only' | 'general',
    mappedRoomId: '',
  });
  const [bookingForm, setBookingForm] = useState({
    locationId: '',
    roomId: '',
    guestLabel: 'Walk-in Guest',
    bookedTier: 'Standard',
    loggedNightlyRate: '2000',
    paymentMode: 'Cash',
    loggedDays: '2',
  });

  const defaultLocId = useMemo(() => {
    if (selectedLocationId !== 'all' && /^\d+$/.test(selectedLocationId)) {
      return selectedLocationId;
    }
    const hotelLoc = locations.find((l) => l.industry === 'Hotel');
    return hotelLoc?.id || locations[0]?.id || '';
  }, [selectedLocationId, locations]);

  useEffect(() => {
    if (!defaultLocId) return;
    setRoomForm((f) => (f.locationId ? f : { ...f, locationId: defaultLocId }));
    setZoneForm((f) => (f.locationId ? f : { ...f, locationId: defaultLocId }));
    setBookingForm((f) => (f.locationId ? f : { ...f, locationId: defaultLocId }));
  }, [defaultLocId]);

  const loadAll = useCallback(async () => {
    if (backendMode !== 'api') return;
    try {
      const [sum, alertList, roomList, ruleList, bookingList] = await Promise.all([
        backendApi.getHospitalitySummary(selectedLocationId),
        backendApi.listFaultAlerts({
          locationId: selectedLocationId,
          caseType: caseFilter,
          status: statusFilter,
        }),
        backendApi.listRooms(selectedLocationId),
        backendApi.listZoneRules(selectedLocationId),
        backendApi.listBookings(selectedLocationId),
      ]);
      setSummary(sum);
      setAlerts(alertList);
      setRooms(roomList);
      setZoneRules(ruleList);
      setBookings(bookingList);
      if (alertList.length > 0 && !alertList.some((a) => a.id === selectedAlertId)) {
        setSelectedAlertId(alertList[0].id);
        setSelectedClipIdx(0);
      }
    } catch {
      // ignore transient offline errors
    }
  }, [backendMode, selectedLocationId, caseFilter, statusFilter, selectedAlertId]);

  useEffect(() => {
    loadAll();
  }, [loadAll, liveRevision]);

  const selectedAlert = useMemo(
    () => alerts.find((a) => a.id === selectedAlertId) || alerts[0] || null,
    [alerts, selectedAlertId]
  );

  const activeClip = useMemo(() => {
    if (!selectedAlert || selectedAlert.clips.length === 0) return null;
    return selectedAlert.clips[Math.min(selectedClipIdx, selectedAlert.clips.length - 1)] || null;
  }, [selectedAlert, selectedClipIdx]);

  const handleStatusChange = async (
    alert: BackendFaultAlert,
    status: 'open' | 'acknowledged' | 'resolved' | 'dismissed',
    note?: string
  ) => {
    setBusyAction(`status-${alert.id}`);
    setFeedback(null);
    try {
      await backendApi.updateFaultAlert(alert.id, status, note);
      await loadAll();
      await refreshWorkspace();
      setFeedback({ type: 'ok', text: `Alert ${alert.alert_code} marked as ${status}.` });
    } catch (err) {
      setFeedback({ type: 'err', text: err instanceof Error ? err.message : 'Failed to update alert.' });
    } finally {
      setBusyAction(null);
    }
  };

  const handleReconcileNow = async () => {
    setBusyAction('reconcile');
    setFeedback(null);
    try {
      const emitted = await backendApi.reconcileHospitality(selectedLocationId);
      await loadAll();
      setFeedback({
        type: 'ok',
        text: `Audit completed: ${emitted.length} new or updated discrepancy alert(s) found.`,
      });
    } catch (err) {
      setFeedback({ type: 'err', text: err instanceof Error ? err.message : 'Reconciliation failed.' });
    } finally {
      setBusyAction(null);
    }
  };

  const handleSimulateCase = async (
    caseType: BackendFaultAlert['case_type']
  ) => {
    setBusyAction(`sim-${caseType}`);
    setFeedback(null);
    try {
      const created = await backendApi.simulateHospitalityCase(caseType, selectedLocationId);
      await loadAll();
      await refreshWorkspace();
      setSelectedAlertId(created.id);
      setSelectedClipIdx(0);
      setClipPlaying(true);
      setFeedback({ type: 'ok', text: `Simulated ${CASE_META[caseType].short}: ${created.title}` });
    } catch (err) {
      setFeedback({ type: 'err', text: err instanceof Error ? err.message : 'Simulation failed.' });
    } finally {
      setBusyAction(null);
    }
  };

  const handleCreateRoom = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!roomForm.locationId || !roomForm.roomNumber.trim()) return;
    setBusyAction('create-room');
    setFeedback(null);
    try {
      await backendApi.createRoom({
        location_id: Number(roomForm.locationId),
        room_number: roomForm.roomNumber.trim(),
        room_tier: roomForm.roomTier,
        expected_nightly_rate: Number(roomForm.expectedNightlyRate) || 2000,
      });
      setRoomForm((f) => ({ ...f, roomNumber: '' }));
      await loadAll();
      setFeedback({ type: 'ok', text: 'Room added to BillGuard tariff register.' });
    } catch (err) {
      setFeedback({ type: 'err', text: err instanceof Error ? err.message : 'Failed to create room.' });
    } finally {
      setBusyAction(null);
    }
  };

  const handleCreateZoneRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!zoneForm.locationId || !zoneForm.cameraId || !zoneForm.zoneName.trim()) return;
    setBusyAction('create-zone');
    setFeedback(null);
    try {
      await backendApi.createZoneRule({
        location_id: Number(zoneForm.locationId),
        camera_id: Number(zoneForm.cameraId),
        zone_name: zoneForm.zoneName.trim(),
        zone_type: zoneForm.zoneType,
        mapped_room_id: zoneForm.mappedRoomId ? Number(zoneForm.mappedRoomId) : null,
        alert_on_non_staff: zoneForm.zoneType === 'restricted_staff_only',
      });
      setZoneForm((f) => ({ ...f, zoneName: '' }));
      await loadAll();
      setFeedback({ type: 'ok', text: 'Camera zone rule saved.' });
    } catch (err) {
      setFeedback({ type: 'err', text: err instanceof Error ? err.message : 'Failed to save zone rule.' });
    } finally {
      setBusyAction(null);
    }
  };

  const handleCreateBooking = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!bookingForm.locationId || !bookingForm.roomId) return;
    setBusyAction('create-booking');
    setFeedback(null);
    try {
      const days = Math.max(1, Number(bookingForm.loggedDays) || 1);
      const now = new Date();
      const out = new Date(now.getTime() + days * 86400_000);
      await backendApi.createBooking({
        location_id: Number(bookingForm.locationId),
        room_id: Number(bookingForm.roomId),
        guest_label: bookingForm.guestLabel.trim() || 'Walk-in Guest',
        booked_tier: bookingForm.bookedTier,
        logged_nightly_rate: Number(bookingForm.loggedNightlyRate) || 0,
        payment_mode: bookingForm.paymentMode,
        check_in_at: now.toISOString(),
        check_out_at: out.toISOString(),
        logged_days: days,
      });
      await loadAll();
      setFeedback({ type: 'ok', text: 'Booking logged and audited against CCTV records.' });
    } catch (err) {
      setFeedback({ type: 'err', text: err instanceof Error ? err.message : 'Failed to log booking.' });
    } finally {
      setBusyAction(null);
    }
  };

  const cameraDevices = useMemo(
    () => devices.filter((d) => d.kind === 'camera'),
    [devices]
  );

  // Also resolve numeric camera IDs from zoneRules or devices if needed for zone rule form
  const [backendDeviceRaw, setBackendDeviceRaw] = useState<Array<{ id: number; camera_id?: number; name: string; device_code: string; kind: string; location_id: number }>>([]);
  useEffect(() => {
    if (backendMode !== 'api') return;
    backendApi.listDevices().then((list) => {
      setBackendDeviceRaw(list as any);
    }).catch(() => {});
  }, [backendMode, devices.length]);

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="rounded-2xl bg-gradient-to-r from-[#0B3B60] to-[#1A6B8E] text-white p-6 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-sky-200">
            <ShieldAlert className="w-4 h-4" /> BillGuard AI • Revenue Leakage &amp; Security Audit
          </div>
          <h2 className="mt-1 text-xl font-bold">
            CCTV vs. Booking Register Verification &amp; Instant Video Evidence
          </h2>
          <p className="mt-1 text-xs text-sky-100 max-w-2xl">
            Automatically detects stay-duration under-reporting, room-tier price downgrades, unregistered cash
            occupancy, and restricted-area intrusions with timestamped video evidence clips.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleReconcileNow}
            disabled={busyAction === 'reconcile'}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-white text-[#0B3B60] text-xs font-semibold hover:bg-sky-50 transition-colors disabled:opacity-60"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${busyAction === 'reconcile' ? 'animate-spin' : ''}`} />
            Run Audit Now
          </button>
          {selectedAlert && (
            <button
              type="button"
              onClick={() => setMobilePreviewAlert(selectedAlert)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-white/15 border border-white/25 text-white text-xs font-semibold hover:bg-white/25 transition-colors"
            >
              <Smartphone className="w-3.5 h-3.5" />
              Owner Mobile Alert Preview
            </button>
          )}
        </div>
      </div>

      {feedback && (
        <div
          className={`rounded-xl border px-4 py-3 text-xs font-medium flex items-center justify-between ${
            feedback.type === 'ok'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          <span>{feedback.text}</span>
          <button type="button" onClick={() => setFeedback(null)} className="text-[11px] underline">
            Dismiss
          </button>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-2xl bg-white border border-slate-200 p-5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Open Fault Alerts</span>
            <AlertOctagon className="w-4 h-4 text-rose-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0B3B60] tabular-nums">
            {summary?.open_alerts ?? 0}
          </p>
          <p className="mt-1 text-xs text-rose-600 font-medium">
            {summary?.critical_alerts ?? 0} critical requiring owner review
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Unaccounted Revenue Detected</span>
            <IndianRupee className="w-4 h-4 text-amber-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-rose-700 tabular-nums">
            {formatINR(summary?.total_unaccounted_amount ?? 0)}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Across open duration, tier &amp; off-book cases
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Stay &amp; Price Mismatches</span>
            <CalendarClock className="w-4 h-4 text-[#1A6B8E]" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0B3B60] tabular-nums">
            {(summary?.stay_duration_count ?? 0) + (summary?.price_tier_count ?? 0)}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {summary?.stay_duration_count ?? 0} duration • {summary?.price_tier_count ?? 0} tier/rate
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Off-Book &amp; Intrusion Events</span>
            <Lock className="w-4 h-4 text-red-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0B3B60] tabular-nums">
            {(summary?.unregistered_guest_count ?? 0) + (summary?.restricted_intrusion_count ?? 0)}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {summary?.unregistered_guest_count ?? 0} unregistered • {summary?.restricted_intrusion_count ?? 0} restricted zone
          </p>
        </div>
      </div>

      {/* Navigation Tabs + Quick Case Simulators */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
        <div className="inline-flex rounded-xl bg-white border border-slate-200 p-1">
          {[
            { id: 'alerts', label: 'Fault Alerts & Evidence', icon: AlertTriangle },
            { id: 'rooms_zones', label: `Rooms & Zones (${rooms.length})`, icon: BedDouble },
            { id: 'bookings', label: `Booking Register (${bookings.length})`, icon: ClipboardList },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id as TabKey)}
              className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold transition-colors ${
                activeTab === tab.id
                  ? 'bg-[#0B3B60] text-white'
                  : 'text-slate-600 hover:text-[#0B3B60] hover:bg-slate-50'
              }`}
            >
              <tab.icon className="w-3.5 h-3.5" />
              {tab.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-medium text-slate-500 mr-1 inline-flex items-center gap-1">
            <Sparkles className="w-3.5 h-3.5 text-[#1A6B8E]" /> Test Reference Case:
          </span>
          {(
            [
              ['stay_duration_mismatch', 'Case 1: Stay'],
              ['price_tier_mismatch', 'Case 2: Price'],
              ['unregistered_guest', 'Case 3: Ghost'],
              ['restricted_intrusion', 'Case 4: Intrusion'],
            ] as const
          ).map(([cType, label]) => (
            <button
              key={cType}
              type="button"
              disabled={busyAction === `sim-${cType}`}
              onClick={() => handleSimulateCase(cType)}
              className="px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-[11px] font-semibold text-[#0B3B60] hover:border-[#1A6B8E] hover:bg-sky-50 transition-colors disabled:opacity-50"
            >
              {busyAction === `sim-${cType}` ? 'Running...' : label}
            </button>
          ))}
        </div>
      </div>

      {/* TAB 1: FAULT ALERTS & VIDEO EVIDENCE */}
      {activeTab === 'alerts' && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
          {/* Left Column: Alert Feed */}
          <div className="xl:col-span-5 space-y-4">
            <div className="rounded-2xl bg-white border border-slate-200 p-4 flex flex-wrap items-center gap-2">
              <select
                value={caseFilter}
                onChange={(e) => setCaseFilter(e.target.value)}
                aria-label="Filter by fault case type"
                className="text-xs font-medium bg-[#F8FAFC] border border-slate-200 rounded-lg px-2.5 py-1.5 text-[#0B3B60]"
              >
                <option value="all">All 4 Cases</option>
                <option value="stay_duration_mismatch">Case 1: Stay Duration</option>
                <option value="price_tier_mismatch">Case 2: Price / Tier</option>
                <option value="unregistered_guest">Case 3: Unregistered Guest</option>
                <option value="restricted_intrusion">Case 4: Restricted Intrusion</option>
              </select>

              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Filter by alert status"
                className="text-xs font-medium bg-[#F8FAFC] border border-slate-200 rounded-lg px-2.5 py-1.5 text-[#0B3B60]"
              >
                <option value="all">All Statuses</option>
                <option value="open">Open</option>
                <option value="acknowledged">Acknowledged</option>
                <option value="resolved">Resolved</option>
              </select>
            </div>

            <div className="space-y-3">
              {alerts.length === 0 ? (
                <div className="rounded-2xl bg-white border border-slate-200 p-8 text-center">
                  <CheckCircle2 className="w-8 h-8 text-emerald-600 mx-auto" />
                  <p className="mt-2 text-sm font-semibold text-[#0B3B60]">No Fault Alerts Found</p>
                  <p className="mt-1 text-xs text-slate-500">
                    All CCTV events match the booking register, or use a Test Reference Case button above to preview.
                  </p>
                </div>
              ) : (
                alerts.map((alert) => {
                  const meta = CASE_META[alert.case_type];
                  const Icon = meta.icon;
                  const active = selectedAlert?.id === alert.id;
                  return (
                    <button
                      key={alert.id}
                      type="button"
                      onClick={() => {
                        setSelectedAlertId(alert.id);
                        setSelectedClipIdx(0);
                        setClipPlaying(true);
                      }}
                      className={`w-full text-left rounded-2xl border p-4 transition-all ${
                        active
                          ? 'bg-sky-50/60 border-[#1A6B8E] shadow-sm'
                          : 'bg-white border-slate-200 hover:border-slate-300'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${meta.badge}`}>
                          <Icon className="w-3 h-3" />
                          {meta.short}
                        </span>
                        <span
                          className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded ${
                            alert.status === 'resolved'
                              ? 'bg-emerald-100 text-emerald-700'
                              : alert.severity === 'critical'
                              ? 'bg-rose-100 text-rose-700'
                              : 'bg-amber-100 text-amber-800'
                          }`}
                        >
                          {alert.status === 'open' ? alert.severity : alert.status}
                        </span>
                      </div>
                      <h3 className="mt-2 text-sm font-bold text-[#0B3B60]">{alert.title}</h3>
                      <p className="mt-1 text-xs text-slate-600 line-clamp-2">{alert.summary}</p>
                      <div className="mt-3 flex items-center justify-between text-[11px] text-slate-500">
                        <span>
                          {alert.location_name} • {new Date(alert.detected_at).toLocaleString()}
                        </span>
                        {alert.unaccounted_amount != null && alert.unaccounted_amount > 0 && (
                          <span className="font-bold text-rose-700">
                            -{formatINR(alert.unaccounted_amount)}
                          </span>
                        )}
                      </div>
                    </button>
                  );
                })
              )}
            </div>
          </div>

          {/* Right Column: Detailed Forensics & Video Evidence Player */}
          <div className="xl:col-span-7">
            {selectedAlert ? (
              <div className="rounded-2xl bg-white border border-slate-200 p-6 space-y-6">
                {/* Alert Header */}
                <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 border-b border-slate-100 pb-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${CASE_META[selectedAlert.case_type].badge}`}>
                        {CASE_META[selectedAlert.case_type].label}
                      </span>
                      <span className="text-[11px] font-mono text-slate-500">
                        {selectedAlert.alert_code}
                      </span>
                    </div>
                    <h3 className="mt-2 text-lg font-bold text-[#0B3B60]">{selectedAlert.title}</h3>
                    <p className="mt-1 text-xs text-slate-600 leading-relaxed">{selectedAlert.summary}</p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    {selectedAlert.status !== 'resolved' && (
                      <button
                        type="button"
                        disabled={busyAction === `status-${selectedAlert.id}`}
                        onClick={() => handleStatusChange(selectedAlert, 'resolved', 'Verified & logged by owner')}
                        className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 transition-colors"
                      >
                        Resolve &amp; Log Event
                      </button>
                    )}
                    {selectedAlert.status === 'open' && (
                      <button
                        type="button"
                        disabled={busyAction === `status-${selectedAlert.id}`}
                        onClick={() => handleStatusChange(selectedAlert, 'acknowledged')}
                        className="px-3 py-1.5 rounded-lg border border-slate-200 text-slate-700 text-xs font-semibold hover:bg-slate-50"
                      >
                        Acknowledge
                      </button>
                    )}
                  </div>
                </div>

                {/* CASE 1: Stay Duration Discrepant Timeline */}
                {selectedAlert.case_type === 'stay_duration_mismatch' && (
                  <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-4 space-y-4">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <div className="rounded-lg bg-white border border-slate-200 p-3">
                        <span className="text-[11px] font-medium text-slate-500">CCTV Observed Activity</span>
                        <div className="mt-1 flex items-baseline justify-between">
                          <span className="text-xl font-bold text-[#0B3B60]">
                            {selectedAlert.observed_days ?? 0} Days
                          </span>
                          <span className="text-[11px] font-semibold text-emerald-700">100% Tracked</span>
                        </div>
                        <div className="mt-2 h-2 rounded-full bg-slate-100 overflow-hidden">
                          <div className="h-full bg-emerald-500 w-full rounded-full" />
                        </div>
                      </div>
                      <div className="rounded-lg bg-white border border-slate-200 p-3">
                        <span className="text-[11px] font-medium text-slate-500">Registered Stay (Booking Log)</span>
                        <div className="mt-1 flex items-baseline justify-between">
                          <span className="text-xl font-bold text-amber-700">
                            {selectedAlert.logged_days ?? 0} Days
                          </span>
                          <span className="text-[11px] font-semibold text-rose-700">
                            Missing {Math.max(0, (selectedAlert.observed_days ?? 0) - (selectedAlert.logged_days ?? 0))} Day(s)
                          </span>
                        </div>
                        <div className="mt-2 h-2 rounded-full bg-slate-100 overflow-hidden">
                          <div
                            className="h-full bg-amber-500 rounded-full"
                            style={{
                              width: `${Math.min(
                                100,
                                Math.round(
                                  ((selectedAlert.logged_days ?? 0) /
                                    Math.max(1, selectedAlert.observed_days ?? 1)) *
                                    100
                                )
                              )}%`,
                            }}
                          />
                        </div>
                      </div>
                    </div>

                    {selectedAlert.timeline && (
                      <div className="rounded-lg bg-slate-900 text-slate-100 p-3.5 text-xs space-y-2">
                        <div className="flex items-center justify-between text-[11px] text-slate-400">
                          <span>Discrepant Timeline Comparison</span>
                          <span>Room {selectedAlert.room_number} • {selectedAlert.booking_ref}</span>
                        </div>
                        <div className="space-y-1.5">
                          <div className="flex items-center gap-2">
                            <span className="w-24 text-[11px] text-sky-300 shrink-0">CCTV Stay</span>
                            <div className="flex-1 h-4 rounded bg-emerald-500/30 border border-emerald-400/50 flex items-center px-2 text-[10px] text-emerald-200">
                              {new Date(selectedAlert.timeline.cctv_start).toLocaleDateString()} →{' '}
                              {new Date(selectedAlert.timeline.cctv_end).toLocaleDateString()} ({selectedAlert.observed_days}d)
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="w-24 text-[11px] text-amber-300 shrink-0">Booking Log</span>
                            <div
                              className="h-4 rounded bg-amber-500/30 border border-amber-400/50 flex items-center px-2 text-[10px] text-amber-200"
                              style={{
                                width: `${Math.max(
                                  25,
                                  Math.round(
                                    ((selectedAlert.logged_days ?? 1) /
                                      Math.max(1, selectedAlert.observed_days ?? 1)) *
                                      100
                                  )
                                )}%`,
                              }}
                            >
                              {new Date(selectedAlert.timeline.booking_start).toLocaleDateString()} →{' '}
                              {new Date(selectedAlert.timeline.booking_end).toLocaleDateString()} ({selectedAlert.logged_days}d)
                            </div>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* CASE 2: Price / Room Tier Financial Summary */}
                {selectedAlert.case_type === 'price_tier_mismatch' && (
                  <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-4 space-y-3">
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <div className="rounded-lg bg-white border border-slate-200 p-3">
                        <span className="text-[11px] text-slate-500">CCTV Room Mapping</span>
                        <p className="mt-1 text-sm font-bold text-[#0B3B60]">
                          Room {selectedAlert.room_number} • {selectedAlert.timeline?.actual_tier || selectedAlert.room_tier}
                        </p>
                        <p className="text-xs font-semibold text-emerald-700 mt-0.5">
                          Expected: {formatINR(selectedAlert.expected_amount ?? 0)}
                        </p>
                      </div>
                      <div className="rounded-lg bg-white border border-slate-200 p-3">
                        <span className="text-[11px] text-slate-500">Connected Booking Record</span>
                        <p className="mt-1 text-sm font-bold text-amber-800">
                          {selectedAlert.booking_ref} • {selectedAlert.timeline?.booked_tier || 'Standard'}
                        </p>
                        <p className="text-xs font-semibold text-amber-700 mt-0.5">
                          Logged: {formatINR(selectedAlert.logged_amount ?? 0)}
                        </p>
                      </div>
                      <div className="rounded-lg bg-rose-50 border border-rose-200 p-3">
                        <span className="text-[11px] text-rose-700 font-semibold">Unaccounted Difference</span>
                        <p className="mt-1 text-xl font-bold text-rose-700 tabular-nums">
                          {formatINR(selectedAlert.unaccounted_amount ?? 0)}
                        </p>
                        <p className="text-[11px] text-rose-600">Revenue loss prevented</p>
                      </div>
                    </div>
                  </div>
                )}

                {/* CASE 3: Unregistered Guest */}
                {selectedAlert.case_type === 'unregistered_guest' && (
                  <div className="rounded-xl bg-rose-50 border border-rose-200 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div>
                      <p className="text-xs font-bold text-rose-900">
                        Room {selectedAlert.room_number} — Guest Activity Detected | No Active Booking Found
                      </p>
                      <p className="text-[11px] text-rose-700 mt-1">
                        Reception key handover / corridor entry verified on CCTV with zero matching PMS register entry.
                      </p>
                    </div>
                    <div className="text-right shrink-0">
                      <span className="text-[11px] text-rose-700">Expected Tariff</span>
                      <p className="text-lg font-bold text-rose-800">
                        {formatINR(selectedAlert.unaccounted_amount ?? 0)}
                      </p>
                    </div>
                  </div>
                )}

                {/* CASE 4: Restricted Intrusion */}
                {selectedAlert.case_type === 'restricted_intrusion' && (
                  <div className="rounded-xl bg-red-50 border border-red-200 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div>
                      <p className="text-xs font-bold text-red-900">
                        Unauthorized Entry Detected — {selectedAlert.timeline?.zone_name || 'Restricted Zone'}
                      </p>
                      <p className="text-[11px] text-red-700 mt-1">
                        Timestamp: {new Date(selectedAlert.detected_at).toLocaleString()} • Instant clip captured
                        without manual scrubbing.
                      </p>
                    </div>
                    <span className="px-2.5 py-1 rounded-lg bg-red-600 text-white text-[11px] font-bold shrink-0">
                      RESTRICTED ALERT
                    </span>
                  </div>
                )}

                {/* Video Evidence Clip Player */}
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Film className="w-4 h-4 text-[#1A6B8E]" />
                      <h4 className="text-sm font-bold text-[#0B3B60]">
                        Video Evidence Clip ({selectedAlert.clips.length})
                      </h4>
                    </div>
                    {selectedAlert.clips.length > 1 && (
                      <div className="flex flex-wrap gap-1.5">
                        {selectedAlert.clips.map((c, idx) => (
                          <button
                            key={c.id}
                            type="button"
                            onClick={() => {
                              setSelectedClipIdx(idx);
                              setClipPlaying(true);
                            }}
                            className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border ${
                              idx === selectedClipIdx
                                ? 'bg-[#0B3B60] text-white border-[#0B3B60]'
                                : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                            }`}
                          >
                            {c.camera_label}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  {activeClip ? (
                    <div className="rounded-xl overflow-hidden border border-slate-200 bg-slate-950">
                      <div className="relative aspect-video bg-slate-950 flex items-center justify-center">
                        <img
                          src={backendApi.getClipMediaUrl(
                            clipPlaying ? activeClip.stream_url : activeClip.thumbnail_url
                          )}
                          alt={activeClip.camera_label}
                          className="w-full h-full object-contain"
                        />
                        <div className="absolute top-3 left-3 px-2.5 py-1 rounded-md bg-black/70 text-white text-[11px] font-medium flex items-center gap-1.5">
                          <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
                          {activeClip.camera_label}
                        </div>
                        <div className="absolute top-3 right-3 px-2.5 py-1 rounded-md bg-black/70 text-slate-200 text-[11px] font-mono">
                          {activeClip.clip_code} • {activeClip.duration_sec}s
                        </div>
                      </div>
                      <div className="px-4 py-2.5 bg-slate-900 text-slate-200 flex flex-wrap items-center justify-between gap-2 text-xs">
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => setClipPlaying((p) => !p)}
                            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-[#1A6B8E] text-white font-semibold hover:bg-[#155a78]"
                          >
                            {clipPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                            {clipPlaying ? 'Pause Clip' : 'Play Clip'}
                          </button>
                          <button
                            type="button"
                            onClick={() => navigate('/dashboard/monitoring')}
                            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700"
                          >
                            <Video className="w-3.5 h-3.5" />
                            View Live Feed
                          </button>
                        </div>
                        <a
                          href={backendApi.getClipMediaUrl(activeClip.video_url)}
                          download={`${activeClip.clip_code}.mp4`}
                          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700"
                        >
                          <Download className="w-3.5 h-3.5" />
                          Download MP4
                        </a>
                      </div>
                    </div>
                  ) : (
                    <div className="rounded-xl border border-dashed border-slate-300 p-6 text-center text-xs text-slate-500">
                      No video clip attached to this alert yet. Live RTSP streams automatically attach rolling MP4 clips.
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="rounded-2xl bg-white border border-slate-200 p-10 text-center text-xs text-slate-500">
                Select an alert on the left to inspect its timeline, financial discrepancy, and video evidence.
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: ROOMS & CAMERA ZONE MAPPING */}
      {activeTab === 'rooms_zones' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Rooms & Tariffs */}
          <div className="rounded-2xl bg-white border border-slate-200 p-6 space-y-5">
            <div>
              <h3 className="text-base font-bold text-[#0B3B60]">Rooms &amp; Expected Tariffs</h3>
              <p className="text-xs text-slate-500">
                Define actual room tiers and nightly rates used to catch price-downgrade and duration mismatches.
              </p>
            </div>
            <form onSubmit={handleCreateRoom} className="grid grid-cols-1 sm:grid-cols-2 gap-3 bg-[#F8FAFC] p-4 rounded-xl border border-slate-200">
              <select
                value={roomForm.locationId}
                onChange={(e) => setRoomForm({ ...roomForm, locationId: e.target.value })}
                aria-label="Room property location"
                className="text-xs bg-white border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
              >
                {locations.map((l) => (
                  <option key={l.id} value={l.id}>{l.name}</option>
                ))}
              </select>
              <input
                type="text"
                required
                placeholder="Room No. (e.g. 305)"
                value={roomForm.roomNumber}
                onChange={(e) => setRoomForm({ ...roomForm, roomNumber: e.target.value })}
                className="text-xs bg-white border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
              />
              <select
                value={roomForm.roomTier}
                onChange={(e) => setRoomForm({ ...roomForm, roomTier: e.target.value })}
                aria-label="Room tier"
                className="text-xs bg-white border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
              >
                <option value="Standard">Standard</option>
                <option value="Deluxe">Deluxe</option>
                <option value="Premium">Premium</option>
                <option value="Suite">Suite</option>
              </select>
              <div className="flex gap-2">
                <input
                  type="number"
                  required
                  min={1}
                  placeholder="Nightly Rate (INR)"
                  value={roomForm.expectedNightlyRate}
                  onChange={(e) => setRoomForm({ ...roomForm, expectedNightlyRate: e.target.value })}
                  className="w-full text-xs bg-white border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
                />
                <button
                  type="submit"
                  disabled={busyAction === 'create-room'}
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-[#0B3B60] text-white text-xs font-semibold shrink-0 hover:bg-[#1A6B8E]"
                >
                  <Plus className="w-3.5 h-3.5" /> Add
                </button>
              </div>
            </form>

            <div className="divide-y divide-slate-100">
              {rooms.map((r) => (
                <div key={r.id} className="py-3 flex items-center justify-between text-xs">
                  <div>
                    <span className="font-bold text-[#0B3B60]">Room {r.room_number}</span>
                    <span className="ml-2 px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                      {r.room_tier}
                    </span>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {r.location_name} {r.corridor_camera_name ? `• Cam: ${r.corridor_camera_name}` : ''}
                    </p>
                  </div>
                  <span className="font-bold text-emerald-700">{formatINR(r.expected_nightly_rate)}/night</span>
                </div>
              ))}
            </div>
          </div>

          {/* Camera Zone Rules */}
          <div className="rounded-2xl bg-white border border-slate-200 p-6 space-y-5">
            <div>
              <h3 className="text-base font-bold text-[#0B3B60]">Camera Zone &amp; Restricted Area Rules</h3>
              <p className="text-xs text-slate-500">
                Assign cameras as Reception, Room Corridor, or Staff-Only Restricted Zones for Case 4 intrusion alerts.
              </p>
            </div>

            <form onSubmit={handleCreateZoneRule} className="grid grid-cols-1 sm:grid-cols-2 gap-3 bg-[#F8FAFC] p-4 rounded-xl border border-slate-200">
              <select
                value={zoneForm.cameraId}
                onChange={(e) => setZoneForm({ ...zoneForm, cameraId: e.target.value })}
                aria-label="Select camera for zone rule"
                required
                className="text-xs bg-white border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
              >
                <option value="">Select Camera...</option>
                {backendDeviceRaw
                  .filter((d) => d.kind === 'camera' && (d as any).camera_id)
                  .map((d) => (
                    <option key={d.id} value={String((d as any).camera_id)}>
                      {d.device_code} • {d.name}
                    </option>
                  ))}
              </select>
              <select
                value={zoneForm.zoneType}
                onChange={(e) => setZoneForm({ ...zoneForm, zoneType: e.target.value as any })}
                aria-label="Zone type"
                className="text-xs bg-white border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
              >
                <option value="restricted_staff_only">Restricted (Staff Only)</option>
                <option value="corridor_room">Room Corridor</option>
                <option value="reception">Reception Desk</option>
                <option value="general">General</option>
              </select>
              <input
                type="text"
                required
                placeholder="Zone Label (e.g. Service Corridor)"
                value={zoneForm.zoneName}
                onChange={(e) => setZoneForm({ ...zoneForm, zoneName: e.target.value })}
                className="text-xs bg-white border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
              />
              <div className="flex gap-2">
                <select
                  value={zoneForm.mappedRoomId}
                  onChange={(e) => setZoneForm({ ...zoneForm, mappedRoomId: e.target.value })}
                  aria-label="Optional mapped room"
                  className="w-full text-xs bg-white border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
                >
                  <option value="">No Specific Room</option>
                  {rooms.map((r) => (
                    <option key={r.id} value={String(r.id)}>
                      Room {r.room_number} ({r.room_tier})
                    </option>
                  ))}
                </select>
                <button
                  type="submit"
                  disabled={busyAction === 'create-zone' || cameraDevices.length === 0}
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-[#0B3B60] text-white text-xs font-semibold shrink-0 hover:bg-[#1A6B8E] disabled:opacity-50"
                >
                  <Plus className="w-3.5 h-3.5" /> Save
                </button>
              </div>
            </form>

            <div className="divide-y divide-slate-100">
              {zoneRules.map((z) => (
                <div key={z.id} className="py-3 flex items-center justify-between text-xs gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <Camera className="w-3.5 h-3.5 text-[#1A6B8E]" />
                      <span className="font-bold text-[#0B3B60]">{z.zone_name}</span>
                    </div>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {z.device_code} ({z.camera_name}) {z.mapped_room_number ? `• Room ${z.mapped_room_number}` : ''}
                    </p>
                  </div>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[10px] font-semibold border ${
                      z.zone_type === 'restricted_staff_only'
                        ? 'bg-red-50 text-red-700 border-red-200'
                        : 'bg-sky-50 text-[#0B3B60] border-sky-200'
                    }`}
                  >
                    {z.zone_type.replace(/_/g, ' ')}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: BOOKING REGISTER / PMS LOG */}
      {activeTab === 'bookings' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-4 rounded-2xl bg-white border border-slate-200 p-6 space-y-4">
            <div>
              <h3 className="text-base font-bold text-[#0B3B60]">Log PMS / Register Entry</h3>
              <p className="text-xs text-slate-500">
                Any mismatch between logged tier/days and room tariff or CCTV activity is flagged automatically.
              </p>
            </div>
            <form onSubmit={handleCreateBooking} className="space-y-3">
              <select
                value={bookingForm.roomId}
                onChange={(e) => setBookingForm({ ...bookingForm, roomId: e.target.value })}
                aria-label="Booking room"
                required
                className="w-full text-xs bg-[#F8FAFC] border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
              >
                <option value="">Select Room...</option>
                {rooms.map((r) => (
                  <option key={r.id} value={String(r.id)}>
                    Room {r.room_number} ({r.room_tier} • {formatINR(r.expected_nightly_rate)})
                  </option>
                ))}
              </select>
              <input
                type="text"
                required
                placeholder="Guest Label"
                value={bookingForm.guestLabel}
                onChange={(e) => setBookingForm({ ...bookingForm, guestLabel: e.target.value })}
                className="w-full text-xs bg-[#F8FAFC] border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
              />
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={bookingForm.bookedTier}
                  onChange={(e) => setBookingForm({ ...bookingForm, bookedTier: e.target.value })}
                  aria-label="Booked tier"
                  className="text-xs bg-[#F8FAFC] border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
                >
                  <option value="Standard">Standard</option>
                  <option value="Deluxe">Deluxe</option>
                  <option value="Premium">Premium</option>
                  <option value="Suite">Suite</option>
                </select>
                <input
                  type="number"
                  required
                  min={0}
                  placeholder="Logged Rate"
                  value={bookingForm.loggedNightlyRate}
                  onChange={(e) => setBookingForm({ ...bookingForm, loggedNightlyRate: e.target.value })}
                  className="text-xs bg-[#F8FAFC] border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="number"
                  required
                  min={1}
                  placeholder="Days"
                  value={bookingForm.loggedDays}
                  onChange={(e) => setBookingForm({ ...bookingForm, loggedDays: e.target.value })}
                  className="text-xs bg-[#F8FAFC] border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
                />
                <select
                  value={bookingForm.paymentMode}
                  onChange={(e) => setBookingForm({ ...bookingForm, paymentMode: e.target.value })}
                  aria-label="Payment mode"
                  className="text-xs bg-[#F8FAFC] border border-slate-200 rounded-lg px-3 py-2 text-[#0B3B60]"
                >
                  <option value="Cash">Cash</option>
                  <option value="UPI">UPI</option>
                  <option value="Card">Card</option>
                </select>
              </div>
              <button
                type="submit"
                disabled={busyAction === 'create-booking' || rooms.length === 0}
                className="w-full py-2.5 rounded-xl bg-[#0B3B60] text-white text-xs font-semibold hover:bg-[#1A6B8E] transition-colors disabled:opacity-50"
              >
                Save &amp; Audit Booking
              </button>
            </form>
          </div>

          <div className="lg:col-span-8 rounded-2xl bg-white border border-slate-200 p-6 overflow-x-auto">
            <h3 className="text-base font-bold text-[#0B3B60] mb-4">Connected Booking Records</h3>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3">Ref</th>
                  <th className="py-2 pr-3">Room</th>
                  <th className="py-2 pr-3">Booked vs Actual Tier</th>
                  <th className="py-2 pr-3">Days</th>
                  <th className="py-2 pr-3">Logged vs Expected</th>
                  <th className="py-2">Payment</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {bookings.map((b) => {
                  const mismatch = b.expected_nightly_rate > b.logged_nightly_rate + 0.01;
                  return (
                    <tr key={b.id}>
                      <td className="py-3 pr-3 font-mono font-semibold text-[#0B3B60]">{b.booking_ref}</td>
                      <td className="py-3 pr-3 font-semibold">Room {b.room_number}</td>
                      <td className="py-3 pr-3">
                        <span className={mismatch ? 'text-rose-700 font-semibold' : 'text-slate-700'}>
                          {b.booked_tier}
                        </span>{' '}
                        <span className="text-slate-400">/ {b.room_tier}</span>
                      </td>
                      <td className="py-3 pr-3">{b.logged_days}d</td>
                      <td className="py-3 pr-3 tabular-nums">
                        <span className={mismatch ? 'text-rose-700 font-bold' : 'text-emerald-700 font-semibold'}>
                          {formatINR(b.logged_total_amount)}
                        </span>{' '}
                        <span className="text-slate-400">
                          (exp {formatINR(b.expected_nightly_rate * b.logged_days)})
                        </span>
                      </td>
                      <td className="py-3">{b.payment_mode}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Owner Mobile Alert Preview Modal */}
      <Modal
        open={Boolean(mobilePreviewAlert)}
        onClose={() => setMobilePreviewAlert(null)}
        title="Owner Mobile Instant Alert Preview"
      >
        {mobilePreviewAlert && (
          <div className="mx-auto max-w-xs rounded-[2rem] border-4 border-slate-900 bg-slate-950 p-4 text-white shadow-xl space-y-4">
            <div className="flex items-center justify-between text-[10px] text-slate-400 px-1">
              <span>BillGuard AI Mobile</span>
              <span>LIVE PUSH</span>
            </div>
            <div className="rounded-xl bg-slate-900 border border-slate-700 p-3 space-y-1.5">
              <div className="flex items-center gap-2 text-xs font-bold text-rose-400">
                <AlertTriangle className="w-3.5 h-3.5" />
                {mobilePreviewAlert.title}
              </div>
              <p className="text-[11px] text-slate-300 leading-relaxed">{mobilePreviewAlert.summary}</p>
            </div>
            {mobilePreviewAlert.clips[0] && (
              <div className="rounded-xl overflow-hidden border border-slate-800 bg-black">
                <img
                  src={backendApi.getClipMediaUrl(mobilePreviewAlert.clips[0].stream_url)}
                  alt={mobilePreviewAlert.clips[0].camera_label}
                  className="w-full aspect-video object-cover"
                />
                <div className="px-3 py-2 text-[10px] text-slate-300 flex items-center justify-between">
                  <span>{mobilePreviewAlert.clips[0].camera_label}</span>
                  <span>{mobilePreviewAlert.clips[0].duration_sec}s</span>
                </div>
              </div>
            )}
            <div className="grid grid-cols-2 gap-2 text-[11px]">
              <button
                type="button"
                onClick={() => {
                  setMobilePreviewAlert(null);
                  navigate('/dashboard/monitoring');
                }}
                className="py-2 rounded-lg bg-[#1A6B8E] font-semibold flex items-center justify-center gap-1"
              >
                <Eye className="w-3.5 h-3.5" /> Live Feed
              </button>
              <button
                type="button"
                onClick={() => {
                  handleStatusChange(mobilePreviewAlert, 'resolved', 'Verified from mobile alert');
                  setMobilePreviewAlert(null);
                }}
                className="py-2 rounded-lg bg-emerald-600 font-semibold"
              >
                Log Event
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
