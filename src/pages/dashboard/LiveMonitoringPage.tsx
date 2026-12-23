import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Camera,
  Cpu,
  VideoOff,
  Users,
  LogIn,
  LogOut,
  Gauge,
  AlertTriangle,
  Settings2,
  Radio,
  Loader2,
  RefreshCw,
  Wifi,
  WifiOff,
  Activity,
} from 'lucide-react';
import { useAppContext } from '../../context/AppContext';
import { backendApi } from '../../services/apiClient';
import {
  DeviceActionModal,
  DeviceModalMode,
} from '../../components/dashboard/DeviceActionModal';
import { ManagedDevice } from '../../types';

type VideoStreamState =
  | 'idle'
  | 'connecting'
  | 'waiting'
  | 'streaming'
  | 'reconnecting'
  | 'offline'
  | 'error';

export function LiveMonitoringPage() {
  const {
    user,
    devices,
    locations,
    selectedLocationId,
    backendMode,
    refreshWorkspace,
    wsStatus,
    liveRevision,
  } = useAppContext();
  const [liveOccupancy, setLiveOccupancy] = useState<any>(null);
  const [visitorSummary, setVisitorSummary] = useState<any>(null);
  const [deviceHealthList, setDeviceHealthList] = useState<any[]>([]);

  const refreshLiveTelemetry = useCallback(async () => {
    if (backendMode !== 'api') return;
    const locArg = selectedLocationId !== 'all' && /^\d+$/.test(selectedLocationId) ? selectedLocationId : undefined;
    try {
      const [occ, vis, devs] = await Promise.all([
        backendApi.getLiveOccupancy(locArg),
        backendApi.getVisitorSummary(locArg),
        backendApi.getDeviceStatus(locArg),
      ]);
      setLiveOccupancy(occ);
      setVisitorSummary(vis);
      setDeviceHealthList(devs.devices || []);
    } catch {
      // Keep current state when offline
    }
  }, [backendMode, selectedLocationId]);

  useEffect(() => {
    refreshLiveTelemetry();
  }, [refreshLiveTelemetry, liveRevision]);

  // Fallback polling only when WebSocket is not actively connected
  useEffect(() => {
    if (backendMode !== 'api' || wsStatus === 'connected') return;
    const timer = window.setInterval(refreshLiveTelemetry, 5000);
    return () => window.clearInterval(timer);
  }, [backendMode, wsStatus, refreshLiveTelemetry]);

  useEffect(() => {
    if (backendMode !== 'api' || deviceHealthList.length === 0) return;
    const knownCodes = new Set(devices.map((d) => d.id));
    if (deviceHealthList.some((d) => !knownCodes.has(d.device_code))) {
      refreshWorkspace();
    }
  }, [backendMode, deviceHealthList, devices, refreshWorkspace]);

  const cameras = useMemo(
    () =>
      devices.filter(
        (d) =>
          d.kind === 'camera' &&
          (selectedLocationId === 'all' ? true : d.locationId === selectedLocationId)
      ),
    [devices, selectedLocationId]
  );

  const [selectedCamId, setSelectedCamId] = useState<string>('');
  const [userPickedCam, setUserPickedCam] = useState(false);

  useEffect(() => {
    if (userPickedCam && cameras.some((c) => c.id === selectedCamId)) return;
    if (cameras.length === 0) return;
    const liveCam =
      deviceHealthList.find((d) => d.has_live_video && cameras.some((c) => c.id === d.device_code)) ||
      deviceHealthList.find((d) => !d.is_demo && d.status === 'Online' && cameras.some((c) => c.id === d.device_code)) ||
      deviceHealthList.find((d) => !d.is_demo && cameras.some((c) => c.id === d.device_code));
    if (liveCam) {
      setSelectedCamId(liveCam.device_code);
    } else if (!selectedCamId || !cameras.some((c) => c.id === selectedCamId)) {
      setSelectedCamId(cameras[0].id);
    }
  }, [cameras, deviceHealthList, selectedCamId, userPickedCam]);

  const activeCamera =
    cameras.find((c) => c.id === selectedCamId) || cameras[0] || devices[0];

  const activeLocation = locations.find((l) => l.id === activeCamera?.locationId);
  const activePiHealth =
    deviceHealthList.find((d) => d.device_code === activeCamera?.id) ||
    deviceHealthList.find((d) => d.health);

  const [modalDevice, setModalDevice] = useState<ManagedDevice | null>(null);
  const [modalMode, setModalMode] = useState<DeviceModalMode>(null);

  // Live Video Streaming State (WebRTC-ready signaling + Authenticated WebSocket Binary Stream + MJPEG Fallback)
  const [frameSrc, setFrameSrc] = useState<string | null>(null);
  const [streamState, setStreamState] = useState<VideoStreamState>('idle');
  const [streamMessage, setStreamMessage] = useState<string>('');
  const [transportLabel, setTransportLabel] = useState<string>('WebSocket (WebRTC-Ready)');
  const [streamReconnectTick, setStreamReconnectTick] = useState(0);
  const prevObjectUrlRef = useRef<string | null>(null);

  const canAttemptStream =
    backendMode === 'api' &&
    Boolean(activeCamera?.id);

  useEffect(() => {
    const revokePrev = () => {
      if (prevObjectUrlRef.current) {
        URL.revokeObjectURL(prevObjectUrlRef.current);
        prevObjectUrlRef.current = null;
      }
    };

    if (!canAttemptStream || !activeCamera?.id) {
      revokePrev();
      setFrameSrc(null);
      setStreamState('idle');
      setStreamMessage('');
      return;
    }

    let cancelled = false;
    let signalingWs: WebSocket | null = null;
    let streamWs: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;
    let retryCount = 0;

    const openVideoWebSocket = () => {
      if (cancelled) return;
      const wsUrl = backendApi.getCameraStreamWsUrl(activeCamera.id);
      if (!wsUrl || typeof WebSocket === 'undefined') {
        const mjpeg = backendApi.getCameraStreamUrl(activeCamera.id);
        if (mjpeg) {
          setTransportLabel('MJPEG Fallback');
          setFrameSrc(mjpeg);
          setStreamState('streaming');
        } else {
          setStreamState('error');
          setStreamMessage('Authentication token missing for video stream.');
        }
        return;
      }

      setTransportLabel('WebSocket (WebRTC-Ready)');
      setStreamState((prev) => (prev === 'offline' || retryCount > 0 ? 'reconnecting' : 'connecting'));
      streamWs = new WebSocket(wsUrl);
      streamWs.binaryType = 'blob';

      streamWs.onopen = () => {
        if (cancelled) return;
        retryCount = 0;
        if (pingTimer) window.clearInterval(pingTimer);
        pingTimer = window.setInterval(() => {
          if (streamWs && streamWs.readyState === WebSocket.OPEN) {
            streamWs.send(JSON.stringify({ type: 'ping' }));
          }
        }, 20000);
      };

      streamWs.onmessage = (evt) => {
        if (cancelled) return;
        if (evt.data instanceof Blob) {
          const nextUrl = URL.createObjectURL(evt.data);
          revokePrev();
          prevObjectUrlRef.current = nextUrl;
          setFrameSrc(nextUrl);
          setStreamState('streaming');
          setStreamMessage('');
        } else if (typeof evt.data === 'string') {
          try {
            const msg = JSON.parse(evt.data);
            if (msg?.type === 'status') {
              if (msg.status === 'offline') {
                setStreamState('offline');
                setStreamMessage('Camera disconnected. Waiting for webcam feed to resume...');
              } else if (msg.status === 'waiting') {
                setStreamState((cur) => (cur === 'streaming' ? 'waiting' : 'waiting'));
                setStreamMessage('Connected to server. Waiting for camera frames...');
              } else if (msg.status === 'streaming') {
                setStreamMessage('');
              }
            }
          } catch {
            // ignore non-json
          }
        }
      };

      streamWs.onerror = () => {
        // handled by onclose
      };

      streamWs.onclose = () => {
        if (pingTimer) {
          window.clearInterval(pingTimer);
          pingTimer = null;
        }
        if (cancelled) return;
        retryCount += 1;
        setStreamState('reconnecting');
        setStreamMessage(`Video stream disconnected. Reconnecting (attempt ${retryCount})...`);
        const delayMs = Math.min(10000, 1500 * Math.pow(1.5, Math.min(retryCount - 1, 4)));
        reconnectTimer = window.setTimeout(openVideoWebSocket, delayMs);
      };
    };

    // Negotiate WebRTC signaling first; fall back cleanly to low-latency WebSocket binary stream
    const sigUrl = backendApi.getWebRtcSignalingWsUrl(activeCamera.id);
    if (sigUrl && typeof WebSocket !== 'undefined') {
      setStreamState('connecting');
      setStreamMessage('Negotiating live stream...');
      signalingWs = new WebSocket(sigUrl);
      signalingWs.onmessage = (evt) => {
        if (cancelled || typeof evt.data !== 'string') return;
        try {
          const msg = JSON.parse(evt.data);
          if (msg?.type === 'webrtc_ready') {
            if (msg.webrtc_media_available) {
              setTransportLabel('WebRTC');
            } else {
              signalingWs?.close();
              openVideoWebSocket();
            }
          } else if (msg?.type === 'fallback_ws_stream') {
            signalingWs?.close();
            openVideoWebSocket();
          }
        } catch {
          openVideoWebSocket();
        }
      };
      signalingWs.onerror = () => {
        if (!cancelled && !streamWs) {
          openVideoWebSocket();
        }
      };
    } else {
      openVideoWebSocket();
    }

    return () => {
      cancelled = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      if (pingTimer) window.clearInterval(pingTimer);
      if (signalingWs) signalingWs.close();
      if (streamWs) streamWs.close();
      revokePrev();
    };
  }, [canAttemptStream, activeCamera?.id, streamReconnectTick]);

  const hasLiveData = Boolean(liveOccupancy?.has_live_hardware);
  const entriesCount = hasLiveData ? liveOccupancy.total_entries : 0;
  const exitsCount = hasLiveData ? liveOccupancy.total_exits : 0;
  const occupancyEstimate = hasLiveData ? liveOccupancy.visitor_occupancy : 0;
  const staffOccupancy = hasLiveData ? liveOccupancy.staff_occupancy : 0;
  const totalPeopleInside = hasLiveData ? liveOccupancy.total_people_inside : 0;
  const occupancyCapacity = activeLocation?.occupancyCapacity ?? 120;
  const occupancyPct = occupancyCapacity > 0 ? Math.round((totalPeopleInside / occupancyCapacity) * 100) : 0;

  const isCameraOnline =
    activePiHealth ? activePiHealth.status === 'Online' : activeCamera?.status === 'Online';
  const latestEntry = liveOccupancy?.latest_entry_event;
  const latestExit = liveOccupancy?.latest_exit_event;
  const recentEvents: any[] = liveOccupancy?.recent_events || [];

  const streamBadgeText =
    streamState === 'streaming'
      ? `Streaming • ${transportLabel}`
      : streamState === 'connecting'
      ? 'Connecting...'
      : streamState === 'waiting'
      ? 'Waiting for frames...'
      : streamState === 'reconnecting'
      ? 'Reconnecting...'
      : streamState === 'offline'
      ? 'Camera Disconnected'
      : streamState === 'error'
      ? 'Stream Error'
      : 'Standby';

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white rounded-2xl border border-slate-200 p-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[#0B3B60] text-white flex items-center justify-center">
            <Camera className="w-5 h-5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-sm font-bold text-[#0B3B60]">
                AI Camera Monitoring Console
              </h2>
              {hasLiveData ? (
                <span className="inline-flex items-center gap-1 rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                  <Radio className="w-3 h-3" />
                  Live Hardware Connected
                </span>
              ) : (
                <span className="inline-flex items-center rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
                  Awaiting Live Camera
                </span>
              )}
              <span
                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-semibold ${
                  wsStatus === 'connected'
                    ? 'border-blue-200 bg-blue-50 text-[#1A6B8E]'
                    : wsStatus === 'reconnecting' || wsStatus === 'connecting'
                    ? 'border-amber-200 bg-amber-50 text-amber-800'
                    : 'border-slate-200 bg-slate-50 text-slate-600'
                }`}
              >
                {wsStatus === 'connected' ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
                {wsStatus === 'connected'
                  ? 'WebSocket Real-Time'
                  : wsStatus === 'reconnecting'
                  ? 'Reconnecting WS...'
                  : wsStatus === 'connecting'
                  ? 'Connecting WS...'
                  : 'Polling Fallback'}
              </span>
            </div>
            <p className="text-xs text-slate-500">
              {activeCamera
                ? `${activeCamera.name} (${activeCamera.id}) • ${activeCamera.locationName}`
                : 'Register or connect a camera to stream live detections and occupancy.'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={activeCamera?.id || ''}
            onChange={(e) => {
              setUserPickedCam(true);
              setSelectedCamId(e.target.value);
            }}
            aria-label="Select camera feed"
            className="rounded-xl border border-slate-200 bg-[#F8FAFC] px-3 py-2 text-xs font-semibold text-[#0B3B60] outline-none"
          >
            {cameras.map((cam) => (
              <option key={cam.id} value={cam.id}>
                {cam.id} — {cam.name} ({cam.locationName})
              </option>
            ))}
          </select>
          {activeCamera && (
            <button
              type="button"
              onClick={() => {
                setModalDevice(activeCamera);
                setModalMode('connect');
              }}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-[#1A6B8E] hover:bg-[#1A6B8E] text-white text-xs font-semibold"
            >
              <Settings2 className="w-3.5 h-3.5" />
              <span>Pair Stream</span>
            </button>
          )}
        </div>
      </div>

      {/* Main Grid: Live Video Player + Telemetry Sidebar */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Live Video Player (8 cols) */}
        <div className="lg:col-span-8 space-y-4">
          <div className="rounded-xl bg-[#0B3B60] border border-slate-800 overflow-hidden flex flex-col">
            <div className="px-4 py-3 border-b border-white/10 flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 text-slate-200">
                <span
                  className={`w-2.5 h-2.5 rounded-full ${
                    isCameraOnline ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'
                  }`}
                />
                <span className="font-semibold text-white">{activeCamera?.name || 'No Camera'}</span>
                <span className="font-mono text-slate-300">({activeCamera?.id})</span>
                <span className="text-slate-400">• {activeCamera?.zone}</span>
              </div>
              <div className="flex items-center gap-2">
                <span
                  className={`px-2.5 py-0.5 rounded border text-[11px] font-medium ${
                    isCameraOnline
                      ? 'bg-emerald-500/15 border-emerald-400/30 text-emerald-300'
                      : 'bg-amber-500/15 border-amber-400/25 text-amber-300'
                  }`}
                >
                  {isCameraOnline ? 'Camera Online' : activeCamera?.status || 'Offline'}
                </span>
                <span className="px-2.5 py-0.5 rounded bg-white/10 border border-white/15 text-slate-200 text-[11px] font-medium">
                  {streamBadgeText}
                </span>
              </div>
            </div>

            <div className="relative flex-1 min-h-[360px] sm:min-h-[420px] flex flex-col items-center justify-center p-4 text-center bg-[#111827]">
              {frameSrc && streamState !== 'offline' ? (
                <div className="relative w-full h-full flex items-center justify-center">
                  <img
                    src={frameSrc}
                    alt={`Live stream for ${activeCamera?.id}`}
                    className="max-h-[440px] w-auto rounded-lg border border-white/10 shadow-lg object-contain"
                  />
                  <span className="absolute top-3 left-3 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-600/90 text-white text-[11px] font-semibold">
                    <span className="w-2 h-2 rounded-full bg-white animate-pulse" />
                    LIVE FEED • {activeCamera?.id}
                  </span>
                  {streamState === 'reconnecting' && (
                    <span className="absolute top-3 right-3 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-600/90 text-white text-[11px] font-semibold">
                      <Loader2 className="w-3 h-3 animate-spin" />
                      Reconnecting...
                    </span>
                  )}
                </div>
              ) : (
                <>
                  <div
                    className="absolute inset-0 opacity-20 pointer-events-none"
                    style={{
                      backgroundImage:
                        'linear-gradient(to right, #334155 1px, transparent 1px), linear-gradient(to bottom, #334155 1px, transparent 1px)',
                      backgroundSize: '44px 44px',
                    }}
                  />
                  <div className="relative z-10 max-w-md space-y-4">
                    <div className="w-16 h-16 rounded-2xl bg-white/10 border border-white/15 flex items-center justify-center mx-auto text-amber-300">
                      {streamState === 'connecting' || streamState === 'waiting' || streamState === 'reconnecting' ? (
                        <Loader2 className="w-8 h-8 animate-spin text-blue-300" />
                      ) : (
                        <VideoOff className="w-8 h-8" />
                      )}
                    </div>
                    <div>
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-500/20 border border-amber-400/30 text-amber-300 text-xs font-semibold">
                        <AlertTriangle className="w-3.5 h-3.5" />
                        <span>{streamBadgeText}</span>
                      </span>
                      <h3 className="mt-3 text-lg font-semibold text-white">
                        {canAttemptStream
                          ? streamState === 'offline'
                            ? 'Camera Disconnected'
                            : 'Waiting for Live Video Frames'
                          : 'No Live Camera Stream Attached'}
                      </h3>
                      <p className="mt-1.5 text-xs text-slate-300 leading-relaxed">
                        {streamMessage ||
                          `Connect your webcam or Raspberry Pi against account ${user.email} (${activeCamera?.id}) to view live YOLO detections here.`}
                      </p>
                    </div>
                    <div className="flex justify-center gap-2.5 pt-2">
                      {canAttemptStream && (
                        <button
                          type="button"
                          onClick={() => setStreamReconnectTick((t) => t + 1)}
                          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-white/10 hover:bg-white/20 text-white text-xs font-semibold border border-white/15"
                        >
                          <RefreshCw className="w-3.5 h-3.5" />
                          <span>Reconnect Stream</span>
                        </button>
                      )}
                      {activeCamera && (
                        <button
                          type="button"
                          onClick={() => {
                            setModalDevice(activeCamera);
                            setModalMode('connect');
                          }}
                          className="px-4 py-2 rounded-xl bg-[#1A6B8E] hover:bg-[#1A6B8E] text-white text-xs font-semibold"
                        >
                          Configure Connection
                        </button>
                      )}
                    </div>
                  </div>
                </>
              )}
            </div>

            <div className="px-4 py-2.5 bg-[#0B3B60] border-t border-white/10 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-300">
              <span>Location: {activeCamera?.locationName}</span>
              <span className="font-mono">Model: {activeCamera?.providerOrModel}</span>
            </div>
          </div>

          {/* Latest Entry / Exit + Recent Events */}
          <div className="rounded-2xl bg-white border border-slate-200 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Activity className="w-4 h-4 text-[#1A6B8E]" />
                <h3 className="text-sm font-bold text-[#0B3B60]">Real-Time Entry &amp; Exit Feed</h3>
              </div>
              <span className="text-[11px] text-slate-500">
                {recentEvents.length} recent event(s)
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="rounded-xl bg-emerald-50/70 border border-emerald-200 p-3.5">
                <div className="flex items-center justify-between text-xs font-semibold text-emerald-800">
                  <span className="inline-flex items-center gap-1.5">
                    <LogIn className="w-3.5 h-3.5" />
                    Latest Entry Event
                  </span>
                  {latestEntry && (
                    <span className="font-mono text-[11px]">
                      {new Date(latestEntry.occurred_at).toLocaleTimeString()}
                    </span>
                  )}
                </div>
                {latestEntry ? (
                  <p className="mt-1.5 text-xs text-emerald-950 font-mono">
                    {latestEntry.pseudonymous_visitor_id || latestEntry.staff_id || 'Visitor'} •{' '}
                    {latestEntry.device_code || activeCamera?.id} • Track {latestEntry.track_id || '—'}
                  </p>
                ) : (
                  <p className="mt-1.5 text-xs text-emerald-800/70">No entry event recorded yet.</p>
                )}
              </div>

              <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                  <span className="inline-flex items-center gap-1.5">
                    <LogOut className="w-3.5 h-3.5" />
                    Latest Exit Event
                  </span>
                  {latestExit && (
                    <span className="font-mono text-[11px]">
                      {new Date(latestExit.occurred_at).toLocaleTimeString()}
                    </span>
                  )}
                </div>
                {latestExit ? (
                  <p className="mt-1.5 text-xs text-slate-800 font-mono">
                    {latestExit.pseudonymous_visitor_id || latestExit.staff_id || 'Visitor'} •{' '}
                    {latestExit.device_code || activeCamera?.id} • Track {latestExit.track_id || '—'}
                  </p>
                ) : (
                  <p className="mt-1.5 text-xs text-slate-500">No exit event recorded yet.</p>
                )}
              </div>
            </div>

            {recentEvents.length > 0 && (
              <div className="overflow-x-auto border border-slate-100 rounded-xl">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                      <th className="py-2 px-3">Event</th>
                      <th className="py-2 px-3">Subject / Track</th>
                      <th className="py-2 px-3">Camera</th>
                      <th className="py-2 px-3">Conf.</th>
                      <th className="py-2 px-3 text-right">Time</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {recentEvents.slice(0, 8).map((ev) => (
                      <tr key={ev.id} className="hover:bg-slate-50">
                        <td className="py-2 px-3">
                          <span
                            className={`inline-flex rounded px-2 py-0.5 text-[11px] font-semibold ${
                              ev.event_type.includes('entry')
                                ? 'bg-emerald-50 text-emerald-700'
                                : 'bg-slate-100 text-slate-700'
                            }`}
                          >
                            {ev.event_type}
                          </span>
                        </td>
                        <td className="py-2 px-3 font-mono text-[#0B3B60]">
                          {ev.pseudonymous_visitor_id || ev.staff_id || 'Anonymous'}{' '}
                          {ev.track_id ? `(${ev.track_id})` : ''}
                        </td>
                        <td className="py-2 px-3 font-mono text-slate-600">
                          {ev.device_code || '—'}
                        </td>
                        <td className="py-2 px-3 tabular-nums text-slate-600">
                          {typeof ev.confidence === 'number' ? `${Math.round(ev.confidence * 100)}%` : '—'}
                        </td>
                        <td className="py-2 px-3 text-right font-mono text-slate-500">
                          {new Date(ev.occurred_at).toLocaleTimeString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* Live Telemetry Counters (4 cols) */}
        <div className="lg:col-span-4 space-y-4">
          <div className="rounded-2xl bg-white border border-slate-200 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-[#0B3B60]">
                Live Server-Reconciled Occupancy
              </h3>
              <span
                className={`text-[11px] font-semibold rounded px-2 py-0.5 border ${
                  hasLiveData
                    ? 'text-emerald-700 bg-emerald-50 border-emerald-200'
                    : 'text-slate-600 bg-slate-50 border-slate-200'
                }`}
              >
                {hasLiveData ? 'Live Database' : 'No Live Events'}
              </span>
            </div>

            <div className="grid grid-cols-1 gap-3">
              <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-4 flex items-center justify-between">
                <div>
                  <p className="text-xs text-slate-500">Current People Inside</p>
                  <p className="text-2xl font-bold text-[#0B3B60] tabular-nums mt-0.5">
                    {totalPeopleInside}
                  </p>
                  <p className="text-[11px] text-slate-500 mt-0.5">
                    Visitors: {occupancyEstimate} • Staff: {staffOccupancy}
                  </p>
                </div>
                <div className="w-10 h-10 rounded-xl bg-blue-100 text-[#1A6B8E] flex items-center justify-center">
                  <Users className="w-5 h-5" />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-3.5">
                  <div className="flex items-center gap-1.5 text-xs text-slate-500">
                    <LogIn className="w-3.5 h-3.5 text-emerald-600" />
                    <span>Total Entries</span>
                  </div>
                  <p className="text-xl font-bold text-[#0B3B60] tabular-nums mt-1">
                    {entriesCount}
                  </p>
                </div>
                <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-3.5">
                  <div className="flex items-center gap-1.5 text-xs text-slate-500">
                    <LogOut className="w-3.5 h-3.5 text-slate-500" />
                    <span>Total Exits</span>
                  </div>
                  <p className="text-xl font-bold text-[#0B3B60] tabular-nums mt-1">
                    {exitsCount}
                  </p>
                </div>
              </div>

              {visitorSummary && (
                <div className="grid grid-cols-3 gap-2">
                  <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-2.5">
                    <p className="text-[11px] text-slate-500">Unique</p>
                    <p className="text-base font-bold text-[#0B3B60] tabular-nums">
                      {visitorSummary.unique_visitors}
                    </p>
                  </div>
                  <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-2.5">
                    <p className="text-[11px] text-slate-500">Returning</p>
                    <p className="text-base font-bold text-[#1A6B8E] tabular-nums">
                      {visitorSummary.returning_visitors}
                    </p>
                  </div>
                  <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-2.5">
                    <p className="text-[11px] text-slate-500">Staff</p>
                    <p className="text-base font-bold text-[#2E8B57] tabular-nums">
                      {visitorSummary.registered_staff}
                    </p>
                  </div>
                </div>
              )}

              <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
                    <Gauge className="w-4 h-4 text-[#1A6B8E]" />
                    <span>Zone Capacity</span>
                  </div>
                  <span className="text-xs font-bold text-[#0B3B60] tabular-nums">
                    {totalPeopleInside} / {occupancyCapacity}
                  </span>
                </div>
                <div className="w-full h-2.5 rounded-full bg-slate-200 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[#1A6B8E] transition-all"
                    style={{ width: `${Math.min(100, occupancyPct)}%` }}
                  />
                </div>
                <p className="text-[11px] text-slate-500">
                  {occupancyPct}% of zone capacity
                </p>
              </div>
            </div>
          </div>

          <div className="rounded-2xl bg-white border border-slate-200 p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-[#0B3B60]">Edge Hardware &amp; Camera Health</h3>
              <Cpu className="w-4 h-4 text-[#1A6B8E]" />
            </div>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between py-1.5 border-b border-slate-100">
                <span className="text-slate-500">Hardware Status</span>
                <span className={`font-semibold ${isCameraOnline ? 'text-emerald-700' : 'text-amber-700'}`}>
                  {activePiHealth?.status || activeCamera?.status}
                </span>
              </div>
              <div className="flex justify-between py-1.5 border-b border-slate-100">
                <span className="text-slate-500">AI Backend / FPS</span>
                <span className="font-semibold text-[#0B3B60]">
                  {activePiHealth?.health
                    ? `${activePiHealth.health.hailo_status} • ${activePiHealth.health.ai_fps ?? '—'} FPS`
                    : 'Not Connected'}
                </span>
              </div>
              <div className="flex justify-between py-1.5 border-b border-slate-100">
                <span className="text-slate-500">CPU / Temp / RAM</span>
                <span className="font-semibold text-[#0B3B60]">
                  {activePiHealth?.health
                    ? `${activePiHealth.health.cpu_usage_pct ?? '—'}% • ${activePiHealth.health.cpu_temp_c ?? '—'}°C • ${activePiHealth.health.ram_usage_pct ?? '—'}%`
                    : '—'}
                </span>
              </div>
              <div className="flex justify-between py-1.5">
                <span className="text-slate-500">Last Sync</span>
                <span className="text-slate-600">
                  {activePiHealth?.last_communication
                    ? new Date(activePiHealth.last_communication).toLocaleTimeString()
                    : activeCamera?.lastActive}
                </span>
              </div>
              {activePiHealth?.health?.error_message && (
                <div className="rounded-lg bg-rose-50 border border-rose-200 px-2.5 py-1.5 text-[11px] text-rose-700">
                  Alert: {activePiHealth.health.error_message}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      <DeviceActionModal
        device={modalDevice}
        mode={modalMode}
        onClose={() => {
          setModalDevice(null);
          setModalMode(null);
        }}
      />
    </div>
  );
}
