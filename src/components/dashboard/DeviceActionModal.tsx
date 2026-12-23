import React, { useEffect, useState } from 'react';
import {
  Camera,
  CreditCard,
  Info,
  CheckCircle2,
  AlertTriangle,
  Cpu,
  Laptop,
  Wifi,
  Play,
  Square,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';
import { Modal } from '../common/Modal';
import { ManagedDevice } from '../../types';
import { useAppContext } from '../../context/AppContext';
import { backendApi } from '../../services/apiClient';

export type DeviceModalMode = 'view' | 'connect' | 'configure' | null;

interface DeviceActionModalProps {
  device: ManagedDevice | null;
  mode: DeviceModalMode;
  onClose: () => void;
}

export function DeviceActionModal({ device, mode, onClose }: DeviceActionModalProps) {
  const { updateDevice, backendMode, refreshWorkspace } = useAppContext();
  const [name, setName] = useState('');
  const [ipAddress, setIpAddress] = useState('');
  const [rtspUrl, setRtspUrl] = useState('');
  const [rtspUsername, setRtspUsername] = useState('');
  const [rtspPassword, setRtspPassword] = useState('');
  const [networkAccessMode, setNetworkAccessMode] = useState<'direct' | 'vpn_tunnel' | 'edge_gateway'>('direct');
  const [cameraIndex, setCameraIndex] = useState(0);
  const [zone, setZone] = useState('');
  const [notes, setNotes] = useState('');
  const [busyAction, setBusyAction] = useState(false);
  const [savedFeedback, setSavedFeedback] = useState<string | null>(null);
  const [errorFeedback, setErrorFeedback] = useState<string | null>(null);
  const [verifyResult, setVerifyResult] = useState<{
    reachable: boolean;
    detail: string;
    is_private_ip: boolean;
    latency_ms?: number | null;
  } | null>(null);

  useEffect(() => {
    if (device) {
      setName(device.name);
      setIpAddress(device.ipAddress || '');
      setRtspUrl('');
      setRtspUsername('');
      setRtspPassword('');
      setNetworkAccessMode(device.networkAccessMode || 'direct');
      setCameraIndex(device.cameraIndex ?? 0);
      setZone(device.zone);
      setNotes(device.notes);
      setSavedFeedback(null);
      setErrorFeedback(null);
      setVerifyResult(null);
    }
  }, [device, mode]);

  if (!device || !mode) return null;

  const connMethod = device.connectionMethod || (device.kind === 'pos' ? 'pos_webhook' : 'ip_cctv_stream');

  const titleMap = {
    view: `Device Telemetry Profile — ${device.id}`,
    connect: `Connect & Verify Hardware — ${device.id}`,
    configure: `Configure Device — ${device.id}`,
  };

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavedFeedback(null);
    setErrorFeedback(null);
    if (backendMode === 'api') {
      setBusyAction(true);
      try {
        await backendApi.updateDeviceConfig(device.id, {
          name: name.trim(),
          zone: zone.trim(),
          ip_address: connMethod === 'ip_cctv_stream' ? ipAddress.trim() || undefined : undefined,
          network_access_mode: connMethod === 'ip_cctv_stream' ? networkAccessMode : undefined,
          camera_index: connMethod === 'laptop_webcam_agent' ? cameraIndex : undefined,
          rtsp_url: connMethod === 'ip_cctv_stream' && rtspUrl.trim() ? rtspUrl.trim() : undefined,
          rtsp_username: connMethod === 'ip_cctv_stream' && rtspUsername.trim() ? rtspUsername.trim() : undefined,
          rtsp_password: connMethod === 'ip_cctv_stream' && rtspPassword ? rtspPassword : undefined,
          installation_notes: notes.trim() || undefined,
        });
        await refreshWorkspace();
        setSavedFeedback('Device configuration updated in PostgreSQL/SQLite backend.');
      } catch (err) {
        setErrorFeedback(err instanceof Error ? err.message : 'Failed to update device configuration.');
      } finally {
        setBusyAction(false);
      }
      return;
    }
    updateDevice(device.id, {
      name,
      zone,
      notes,
    });
    setSavedFeedback('Device configuration updated.');
  };

  const handleVerifyRtspStream = async () => {
    setBusyAction(true);
    setSavedFeedback(null);
    setErrorFeedback(null);
    try {
      if (ipAddress.trim() || rtspUrl.trim() || rtspUsername.trim() || rtspPassword) {
        await backendApi.updateDeviceConfig(device.id, {
          ip_address: ipAddress.trim() || undefined,
          network_access_mode: networkAccessMode,
          rtsp_url: rtspUrl.trim() || undefined,
          rtsp_username: rtspUsername.trim() || undefined,
          rtsp_password: rtspPassword || undefined,
        });
      }
      const res = await backendApi.verifyDeviceStream(device.id);
      let detailMsg = res.detail;
      if (res.reachable) {
        const started = await backendApi.startDeviceStream(device.id);
        detailMsg = `${res.detail} Live YOLO stream started (${started.ai_processing_status}).`;
      }
      setVerifyResult({
        reachable: res.reachable,
        detail: detailMsg,
        is_private_ip: res.is_private_ip,
        latency_ms: res.latency_ms,
      });
      await refreshWorkspace();
    } catch (err) {
      setErrorFeedback(err instanceof Error ? err.message : 'Stream connectivity verification failed.');
    } finally {
      setBusyAction(false);
    }
  };

  const handleToggleRtspWorker = async (action: 'start' | 'stop') => {
    setBusyAction(true);
    setSavedFeedback(null);
    setErrorFeedback(null);
    try {
      const res =
        action === 'start'
          ? await backendApi.startDeviceStream(device.id)
          : await backendApi.stopDeviceStream(device.id);
      setSavedFeedback(res.detail);
      await refreshWorkspace();
    } catch (err) {
      setErrorFeedback(err instanceof Error ? err.message : `Failed to ${action} AI RTSP pipeline.`);
    } finally {
      setBusyAction(false);
    }
  };

  const renderDeviceIcon = () => {
    if (connMethod === 'raspberry_pi_agent') return <Cpu className="w-5 h-5" />;
    if (connMethod === 'laptop_webcam_agent') return <Laptop className="w-5 h-5" />;
    if (device.kind === 'pos') return <CreditCard className="w-5 h-5" />;
    return <Camera className="w-5 h-5" />;
  };

  return (
    <Modal
      open={Boolean(device && mode)}
      onClose={onClose}
      title={titleMap[mode]}
      subtitle={`${device.deviceType} • ${device.locationName}`}
    >
      <div className="space-y-4">
        <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 flex items-start gap-2.5 text-xs text-slate-700">
          <AlertTriangle className="w-4 h-4 text-[#1A6B8E] shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold">
              Status: {device.status} • Camera: {device.cameraStatus || device.status} • AI:{' '}
              {device.aiProcessingStatus || 'Pending'}
              {device.aiFps ? ` (${device.aiFps} FPS)` : ''}
            </p>
            <p className="mt-0.5 text-slate-500">
              Registration does not assume live connectivity. Hardware is marked Online only after agent activation or stream verification succeeds.
            </p>
          </div>
        </div>

        {mode === 'view' && (
          <div className="space-y-3 text-sm">
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-[#F8FAFC] p-3 border border-slate-200">
                <p className="text-[11px] text-slate-500">Device ID</p>
                <p className="font-mono font-semibold text-[#0B3B60] mt-0.5">{device.id}</p>
              </div>
              <div className="rounded-xl bg-[#F8FAFC] p-3 border border-slate-200">
                <p className="text-[11px] text-slate-500">Connection Method</p>
                <p className="font-semibold text-[#0B3B60] mt-0.5">{connMethod}</p>
              </div>
              <div className="rounded-xl bg-[#F8FAFC] p-3 border border-slate-200">
                <p className="text-[11px] text-slate-500">Location &amp; Zone</p>
                <p className="font-semibold text-[#0B3B60] mt-0.5">
                  {device.locationName} ({device.zone})
                </p>
              </div>
              <div className="rounded-xl bg-[#F8FAFC] p-3 border border-slate-200">
                <p className="text-[11px] text-slate-500">Last Heartbeat</p>
                <p className="font-medium text-slate-700 mt-0.5">{device.lastActive}</p>
              </div>
            </div>
            <div className="rounded-xl bg-[#F8FAFC] p-3 border border-slate-200">
              <p className="text-[11px] text-slate-500">Masked Endpoint / Camera Interface</p>
              <p className="font-mono text-xs text-slate-700 mt-0.5 break-all">
                {device.ipOrEndpoint}
                {device.isPrivateIp ? ' (Private LAN — requires VPN/Gateway from cloud)' : ''}
              </p>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">{device.notes}</p>
          </div>
        )}

        {mode === 'connect' && (
          <div className="space-y-4">
            <div className="flex items-center gap-3 p-3.5 rounded-xl bg-slate-50 border border-slate-200">
              <div className="w-10 h-10 rounded-xl bg-[#0B3B60] text-white flex items-center justify-center shrink-0">
                {renderDeviceIcon()}
              </div>
              <div className="text-xs">
                <p className="font-semibold text-[#0B3B60]">{device.name}</p>
                <p className="text-slate-500">
                  {connMethod === 'raspberry_pi_agent' &&
                    'Raspberry Pi 5 initiates outbound HTTPS + WebSocket connection with its device token.'}
                  {connMethod === 'ip_cctv_stream' &&
                    'FastAPI AI Processing server verifies & ingests the RTSP feed into YOLOv8.'}
                  {connMethod === 'laptop_webcam_agent' &&
                    'Local Python webcam agent opens the OS camera index and streams frames + events over authenticated WebSockets.'}
                  {connMethod === 'pos_webhook' &&
                    'Requires POS API key & signed webhook deliveries to FastAPI.'}
                </p>
              </div>
            </div>

            {connMethod === 'ip_cctv_stream' && (
              <div className="space-y-3">
                <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 text-xs space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-[#0B3B60]">Camera IP &amp; RTSP Connection</span>
                    {device.networkAccessMode && (
                      <span className="px-2 py-0.5 rounded bg-slate-200 text-slate-700 font-mono text-[10px]">
                        mode: {device.networkAccessMode}
                      </span>
                    )}
                  </div>
                  <p className="font-mono text-[11px] text-slate-500 break-all">
                    Saved: {device.ipOrEndpoint}
                  </p>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                        Camera IP Address
                      </label>
                      <input
                        type="text"
                        placeholder="192.168.1.50"
                        value={ipAddress}
                        onChange={(e) => setIpAddress(e.target.value)}
                        className="w-full px-2.5 py-1.5 text-xs font-mono rounded-lg border border-slate-200 bg-white outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                        Network Access Mode
                      </label>
                      <select
                        value={networkAccessMode}
                        onChange={(e) =>
                          setNetworkAccessMode(e.target.value as 'direct' | 'vpn_tunnel' | 'edge_gateway')
                        }
                        className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 bg-white outline-none"
                      >
                        <option value="direct">Direct (Same LAN / Public)</option>
                        <option value="vpn_tunnel">VPN Tunnel</option>
                        <option value="edge_gateway">On-Site Edge Gateway</option>
                      </select>
                    </div>
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                      RTSP Stream URL (leave blank to keep saved)
                    </label>
                    <input
                      type="text"
                      placeholder="rtsp://192.168.1.50:554/stream1"
                      value={rtspUrl}
                      onChange={(e) => setRtspUrl(e.target.value)}
                      className="w-full px-2.5 py-1.5 text-xs font-mono rounded-lg border border-slate-200 bg-white outline-none"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                        Camera Username (optional)
                      </label>
                      <input
                        type="text"
                        value={rtspUsername}
                        onChange={(e) => setRtspUsername(e.target.value)}
                        className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 bg-white outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-700 mb-1">
                        Camera Password (encrypted)
                      </label>
                      <input
                        type="password"
                        value={rtspPassword}
                        onChange={(e) => setRtspPassword(e.target.value)}
                        className="w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 bg-white outline-none"
                      />
                    </div>
                  </div>
                  {device.isPrivateIp && (
                    <p className="text-amber-800 bg-amber-50 border border-amber-200 rounded-lg p-2 mt-1">
                      Private LAN IP detected ({device.ipAddress}). Cloud-hosted servers cannot connect directly to private LAN cameras unless routed via WireGuard/VPN tunnel or an on-site edge gateway.
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={busyAction}
                    onClick={handleVerifyRtspStream}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#0B3B60] hover:bg-[#1A6B8E] text-white text-xs font-semibold disabled:opacity-50"
                  >
                    <Wifi className="w-3.5 h-3.5" />
                    <span>{busyAction ? 'Probing Stream...' : 'Verify Stream Connectivity'}</span>
                  </button>
                  <button
                    type="button"
                    disabled={busyAction}
                    onClick={() => handleToggleRtspWorker('start')}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold disabled:opacity-50"
                  >
                    <Play className="w-3.5 h-3.5" />
                    <span>Start YOLO Stream</span>
                  </button>
                  <button
                    type="button"
                    disabled={busyAction}
                    onClick={() => handleToggleRtspWorker('stop')}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 text-slate-700 hover:bg-slate-50 text-xs font-semibold disabled:opacity-50"
                  >
                    <Square className="w-3.5 h-3.5" />
                    <span>Stop Stream</span>
                  </button>
                </div>

                {verifyResult && (
                  <div
                    className={`rounded-xl p-3 border text-xs flex items-start gap-2 ${
                      verifyResult.reachable
                        ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                        : 'bg-rose-50 border-rose-200 text-rose-900'
                    }`}
                  >
                    {verifyResult.reachable ? (
                      <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                    ) : (
                      <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                    )}
                    <div>
                      <p className="font-semibold">
                        {verifyResult.reachable ? 'RTSP Stream Verified Online' : 'Stream Verification Failed'}
                      </p>
                      <p className="mt-0.5">{verifyResult.detail}</p>
                    </div>
                  </div>
                )}
              </div>
            )}

            {connMethod === 'raspberry_pi_agent' && (
              <div className="rounded-xl bg-blue-50 border border-blue-200 p-3 text-xs text-blue-950 space-y-2">
                <p className="font-semibold flex items-center gap-1.5">
                  <Info className="w-4 h-4 text-[#1A6B8E]" />
                  Run on Raspberry Pi 5 (Outbound HTTPS + Offline SQLite Queue):
                </p>
                <pre className="bg-white border border-blue-200 rounded-lg p-2.5 font-mono text-[11px] overflow-x-auto select-all">
{`export BILLGUARD_DEVICE_ID="${device.id}"
export BILLGUARD_REG_CODE="<YOUR_REGISTRATION_CODE>"
export BILLGUARD_CLOUD_URL="http://<SERVER_HOST>:8000/api/v1"
python ai_processing/main.py`}
                </pre>
              </div>
            )}

            {connMethod === 'laptop_webcam_agent' && (
              <div className="rounded-xl bg-blue-50 border border-blue-200 p-3 text-xs text-blue-950 space-y-2">
                <p className="font-semibold flex items-center gap-1.5">
                  <Laptop className="w-4 h-4 text-[#1A6B8E]" />
                  Run Local Python Webcam Agent (Camera Index {device.cameraIndex ?? 0}):
                </p>
                <pre className="bg-white border border-blue-200 rounded-lg p-2.5 font-mono text-[11px] overflow-x-auto select-all">
{`python BuildGuardAI_Hardware/ai_processing/webcam_live.py --camera-index ${device.cameraIndex ?? 0} --device-id "${device.id}" --device-token "<YOUR_DEVICE_TOKEN>"`}
                </pre>
                <p className="text-[11px] text-slate-600">
                  Tip: Run <code className="font-mono">python BuildGuardAI_Hardware/ai_processing/webcam_live.py --list-cameras</code> to discover available webcam indices.
                </p>
              </div>
            )}

            {errorFeedback && (
              <div className="rounded-xl bg-rose-50 border border-rose-200 p-3 flex items-start gap-2 text-xs text-rose-900">
                <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                <span>{errorFeedback}</span>
              </div>
            )}

            {savedFeedback && (
              <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-3 flex items-start gap-2 text-xs text-emerald-900">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                <span>{savedFeedback}</span>
              </div>
            )}

            <div className="flex justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={refreshWorkspace}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Refresh Status</span>
              </button>
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Close
              </button>
            </div>
          </div>
        )}

        {mode === 'configure' && (
          <form onSubmit={handleSaveConfig} className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Display Name
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 focus:border-[#1A6B8E] outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Zone / Counter Label
                </label>
                <input
                  type="text"
                  required
                  value={zone}
                  onChange={(e) => setZone(e.target.value)}
                  className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 focus:border-[#1A6B8E] outline-none"
                />
              </div>
            </div>

            {connMethod === 'ip_cctv_stream' && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Camera IP Address
                    </label>
                    <input
                      type="text"
                      placeholder="192.168.1.50"
                      value={ipAddress}
                      onChange={(e) => setIpAddress(e.target.value)}
                      className="w-full px-3 py-2 text-xs font-mono rounded-xl border border-slate-200 focus:border-[#1A6B8E] outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Network Access Mode
                    </label>
                    <select
                      value={networkAccessMode}
                      onChange={(e) =>
                        setNetworkAccessMode(e.target.value as 'direct' | 'vpn_tunnel' | 'edge_gateway')
                      }
                      className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white outline-none"
                    >
                      <option value="direct">Direct Reachable IP / Localhost</option>
                      <option value="vpn_tunnel">VPN Tunnel (WireGuard / OpenVPN)</option>
                      <option value="edge_gateway">Local Edge Gateway Relay</option>
                    </select>
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Replace RTSP Stream URL (leave blank to keep encrypted value)
                  </label>
                  <input
                    type="text"
                    placeholder="rtsp://192.168.1.50:554/stream1"
                    value={rtspUrl}
                    onChange={(e) => setRtspUrl(e.target.value)}
                    className="w-full px-3 py-2 text-xs font-mono rounded-xl border border-slate-200 focus:border-[#1A6B8E] outline-none"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      RTSP Username (optional)
                    </label>
                    <input
                      type="text"
                      value={rtspUsername}
                      onChange={(e) => setRtspUsername(e.target.value)}
                      className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      RTSP Password (encrypted)
                    </label>
                    <input
                      type="password"
                      value={rtspPassword}
                      onChange={(e) => setRtspPassword(e.target.value)}
                      className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 outline-none"
                    />
                  </div>
                </div>
              </>
            )}

            {connMethod === 'laptop_webcam_agent' && (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  OS Camera Index
                </label>
                <input
                  type="number"
                  min={0}
                  max={32}
                  value={cameraIndex}
                  onChange={(e) => setCameraIndex(Number(e.target.value) || 0)}
                  className="w-full px-3 py-2 text-xs font-mono rounded-xl border border-slate-200 outline-none"
                />
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Operational Notes
              </label>
              <textarea
                rows={2}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 focus:border-[#1A6B8E] outline-none"
              />
            </div>

            {errorFeedback && (
              <div className="rounded-xl bg-rose-50 border border-rose-200 p-3 flex items-start gap-2 text-xs text-rose-900">
                <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                <span>{errorFeedback}</span>
              </div>
            )}

            {savedFeedback && (
              <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-3 flex items-start gap-2 text-xs text-emerald-900">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                <span>{savedFeedback}</span>
              </div>
            )}

            <div className="flex justify-end gap-2.5">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busyAction}
                className="px-4 py-2 rounded-xl bg-[#1A6B8E] hover:bg-[#1A6B8E] text-white text-xs font-semibold disabled:opacity-50"
              >
                {busyAction ? 'Saving...' : 'Save Settings'}
              </button>
            </div>
          </form>
        )}
      </div>
    </Modal>
  );
}
