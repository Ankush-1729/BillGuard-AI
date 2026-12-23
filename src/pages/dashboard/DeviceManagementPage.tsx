import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Camera,
  CreditCard,
  Plus,
  Search,
  Eye,
  Plug,
  Settings2,
  ShieldAlert,
  Cpu,
  KeyRound,
  Ban,
  Laptop,
  Wifi,
  AlertTriangle,
} from 'lucide-react';
import { useAppContext } from '../../context/AppContext';
import { backendApi } from '../../services/apiClient';
import { Modal } from '../../components/common/Modal';
import {
  DeviceActionModal,
  DeviceModalMode,
} from '../../components/dashboard/DeviceActionModal';
import { DeviceKind, HardwareConnectionMethod, ManagedDevice } from '../../types';

type ConnectionSelectorType = 'raspberry_pi' | 'ip_cctv' | 'laptop_webcam' | 'pos';

function isPrivateIpHint(value: string): boolean {
  const v = value.trim().toLowerCase();
  if (!v) return false;
  return (
    v.includes('192.168.') ||
    v.includes('10.') ||
    v.includes('127.0.0.1') ||
    v.includes('localhost') ||
    /172\.(1[6-9]|2\d|3[0-1])\./.test(v)
  );
}

function formatConnectionMethodLabel(method?: HardwareConnectionMethod): string {
  switch (method) {
    case 'raspberry_pi_agent':
      return 'Raspberry Pi Agent';
    case 'ip_cctv_stream':
      return 'Direct IP CCTV (RTSP)';
    case 'laptop_webcam_agent':
      return 'Laptop / PC Webcam';
    case 'pos_webhook':
      return 'POS Webhook';
    default:
      return 'IP CCTV / Vision';
  }
}

export function DeviceManagementPage() {
  const { devices, locations, backendMode, addDevice, refreshWorkspace, liveRevision } = useAppContext();
  const [search, setSearch] = useState('');
  const [kindFilter, setKindFilter] = useState<'all' | DeviceKind>('all');
  const [connectionFilter, setConnectionFilter] = useState<'all' | HardwareConnectionMethod>('all');
  const [registerOpen, setRegisterOpen] = useState(false);
  const [registerError, setRegisterError] = useState<string | null>(null);
  const [issuedCreds, setIssuedCreds] = useState<{
    deviceCode: string;
    connectionMethod: HardwareConnectionMethod;
    registrationCode: string;
    deviceToken: string;
    cameraIndex?: number;
  } | null>(null);
  const [autoConnectBanner, setAutoConnectBanner] = useState<{
    deviceCode: string;
    ok: boolean;
    message: string;
  } | null>(null);
  const [registerBusy, setRegisterBusy] = useState(false);
  const [rtspManuallyEdited, setRtspManuallyEdited] = useState(false);
  const [liveStatusMap, setLiveStatusMap] = useState<Record<string, any>>({});

  const [modalDevice, setModalDevice] = useState<ManagedDevice | null>(null);
  const [modalMode, setModalMode] = useState<DeviceModalMode>(null);

  const [selectorType, setSelectorType] = useState<ConnectionSelectorType>('raspberry_pi');
  const [formState, setFormState] = useState({
    name: 'Main Entrance Pi 5 AI',
    deviceType: 'Raspberry Pi 5 + AI Camera',
    hardwareModel: 'Raspberry Pi 5 (8GB) + Hailo-8L',
    providerOrModel: 'Raspberry Pi 5 + Hailo-8L',
    locationId: locations[0]?.id || '',
    zone: 'Main Entrance',
    ipAddress: '',
    rtspUrl: '',
    rtspUsername: '',
    rtspPassword: '',
    networkAccessMode: 'direct' as 'direct' | 'vpn_tunnel' | 'edge_gateway',
    cameraIndex: 0,
    installationNotes: '',
  });

  const handleSelectConnectionType = (nextType: ConnectionSelectorType) => {
    setSelectorType(nextType);
    if (nextType === 'raspberry_pi') {
      setFormState((prev) => ({
        ...prev,
        name: 'Entrance Raspberry Pi 5 AI',
        deviceType: 'Raspberry Pi 5 + AI Camera',
        hardwareModel: 'Raspberry Pi 5 (8GB) + Hailo-8L',
        providerOrModel: 'Raspberry Pi AI Agent',
        zone: 'Main Entrance',
      }));
    } else if (nextType === 'ip_cctv') {
      setFormState((prev) => ({
        ...prev,
        name: 'Lobby IP CCTV Camera',
        deviceType: 'IP CCTV Camera (RTSP)',
        hardwareModel: 'RTSP / ONVIF Network Camera',
        providerOrModel: 'ONVIF IP Camera',
        zone: 'Lobby Entrance',
      }));
    } else if (nextType === 'laptop_webcam') {
      setFormState((prev) => ({
        ...prev,
        name: 'Front Desk Laptop Webcam',
        deviceType: 'Laptop / PC Webcam (Python Agent)',
        hardwareModel: 'Local Workstation Webcam',
        providerOrModel: 'OpenCV / YOLOv8n Webcam Agent',
        zone: 'Front Desk Entry',
        cameraIndex: 0,
      }));
    } else {
      setFormState((prev) => ({
        ...prev,
        name: 'Main Counter POS',
        deviceType: 'POS Terminal',
        hardwareModel: 'Cloud POS Webhook',
        providerOrModel: 'Petpooja / Square POS',
        zone: 'Checkout Counter',
      }));
    }
  };

  useEffect(() => {
    if (backendMode !== 'api') return;
    backendApi
      .getDeviceStatus()
      .then((res) => {
        const map: Record<string, any> = {};
        (res.devices || []).forEach((d: any) => {
          map[d.device_code] = d;
        });
        setLiveStatusMap(map);
      })
      .catch(() => {});
  }, [backendMode, devices.length, liveRevision]);

  useEffect(() => {
    if (locations.length > 0 && !locations.some((l) => l.id === formState.locationId)) {
      setFormState((prev) => ({ ...prev, locationId: locations[0].id }));
    }
  }, [locations, formState.locationId]);

  const filteredDevices = useMemo(() => {
    return devices
      .filter((d) => (kindFilter === 'all' ? true : d.kind === kindFilter))
      .filter((d) => (connectionFilter === 'all' ? true : d.connectionMethod === connectionFilter))
      .filter((d) => {
        if (!search.trim()) return true;
        const q = search.toLowerCase();
        return (
          d.id.toLowerCase().includes(q) ||
          d.name.toLowerCase().includes(q) ||
          d.deviceType.toLowerCase().includes(q) ||
          (d.ipAddress || '').toLowerCase().includes(q) ||
          d.locationName.toLowerCase().includes(q) ||
          d.providerOrModel.toLowerCase().includes(q)
        );
      });
  }, [devices, kindFilter, connectionFilter, search]);

  const posList = filteredDevices.filter((d) => d.kind === 'pos');

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setRegisterError(null);
    if (!formState.locationId) {
      setRegisterError('Please add a Business Location first before registering a device.');
      return;
    }

    const kindMap: Record<ConnectionSelectorType, 'raspberry_pi' | 'camera' | 'laptop_webcam' | 'pos'> = {
      raspberry_pi: 'raspberry_pi',
      ip_cctv: 'camera',
      laptop_webcam: 'laptop_webcam',
      pos: 'pos',
    };
    const methodMap: Record<ConnectionSelectorType, HardwareConnectionMethod> = {
      raspberry_pi: 'raspberry_pi_agent',
      ip_cctv: 'ip_cctv_stream',
      laptop_webcam: 'laptop_webcam_agent',
      pos: 'pos_webhook',
    };

    const loc = locations.find((l) => l.id === formState.locationId);
    setRegisterBusy(true);
    setAutoConnectBanner(null);
    try {
      if (backendMode === 'api' && /^\d+$/.test(formState.locationId)) {
        const regRes = await backendApi.registerDevice({
          location_id: Number(formState.locationId),
          name: formState.name,
          kind: kindMap[selectorType],
          connection_method: methodMap[selectorType],
          device_type: formState.deviceType,
          hardware_model: formState.hardwareModel,
          installation_notes: formState.installationNotes.trim() || undefined,
          zone: formState.zone,
          model_name: formState.providerOrModel,
          ip_address: selectorType === 'ip_cctv' ? formState.ipAddress.trim() || undefined : undefined,
          network_access_mode: selectorType === 'ip_cctv' ? formState.networkAccessMode : undefined,
          camera_index: selectorType === 'laptop_webcam' ? formState.cameraIndex : undefined,
          rtsp_url: selectorType === 'ip_cctv' ? formState.rtspUrl.trim() || undefined : undefined,
          rtsp_username: selectorType === 'ip_cctv' && formState.rtspUsername.trim() ? formState.rtspUsername.trim() : undefined,
          rtsp_password: selectorType === 'ip_cctv' && formState.rtspPassword ? formState.rtspPassword : undefined,
        });
        setIssuedCreds({
          deviceCode: regRes.device.device_code,
          connectionMethod: regRes.device.connection_method,
          registrationCode: regRes.registration_code,
          deviceToken: regRes.device_token,
          cameraIndex: selectorType === 'laptop_webcam' ? formState.cameraIndex : undefined,
        });

        // For IP CCTV with RTSP URL, automatically test connectivity and start YOLO stream if reachable
        if (selectorType === 'ip_cctv' && formState.rtspUrl.trim()) {
          try {
            const verifyRes = await backendApi.verifyDeviceStream(regRes.device.device_code);
            if (verifyRes.reachable) {
              await backendApi.startDeviceStream(regRes.device.device_code);
              setAutoConnectBanner({
                deviceCode: regRes.device.device_code,
                ok: true,
                message: `Stream verified (${verifyRes.width || '?'}x${verifyRes.height || '?'}) and live YOLO feed connected automatically! Open Live Monitoring to view.`,
              });
            } else {
              setAutoConnectBanner({
                deviceCode: regRes.device.device_code,
                ok: false,
                message: `Saved as Offline (${verifyRes.detail}) — check the camera IP/RTSP port/credentials or VPN access, then click Connect to retry.`,
              });
            }
          } catch (probeErr) {
            setAutoConnectBanner({
              deviceCode: regRes.device.device_code,
              ok: false,
              message: probeErr instanceof Error ? probeErr.message : 'Auto-verify failed; device remains Pending/Offline.',
            });
          }
        }
        await refreshWorkspace();
      } else {
        const token = await addDevice({
          id: `BG-DEV-${Date.now().toString().slice(-3)}`,
          name: formState.name,
          kind: selectorType === 'pos' ? 'pos' : 'camera',
          deviceType: formState.deviceType,
          connectionMethod: methodMap[selectorType],
          providerOrModel: formState.providerOrModel,
          locationId: formState.locationId,
          locationName: loc?.name || 'Location',
          zone: formState.zone,
          status: 'Pending',
          healthLabel: 'Pending',
          lastActive: 'Pending connection',
          ipOrEndpoint: selectorType === 'ip_cctv' ? formState.rtspUrl : 'Edge Agent',
          notes: 'Registered offline.',
        });
        if (token) {
          setIssuedCreds({
            deviceCode: 'BG-DEV',
            connectionMethod: methodMap[selectorType],
            registrationCode: '',
            deviceToken: token,
          });
        }
      }
      setRtspManuallyEdited(false);
      setRegisterOpen(false);
    } catch (err) {
      setRegisterError(err instanceof Error ? err.message : 'Unable to register device.');
    } finally {
      setRegisterBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Toolbar */}
      <div className="rounded-2xl bg-white border border-slate-200 p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search device ID, IP, type, location..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-8 pr-3 py-2 text-xs rounded-xl border border-slate-200 focus:border-[#1A6B8E] outline-none w-64"
            />
          </div>

          <div className="inline-flex flex-wrap rounded-xl bg-[#F8FAFC] p-1 border border-slate-200">
            {(
              [
                { key: 'all', label: `All (${devices.length})` },
                { key: 'raspberry_pi_agent', label: 'Raspberry Pi' },
                { key: 'ip_cctv_stream', label: 'IP CCTV' },
                { key: 'laptop_webcam_agent', label: 'Laptop Webcam' },
                { key: 'pos_webhook', label: 'POS' },
              ] as const
            ).map((tab) => (
              <button
                key={tab.key}
                type="button"
                onClick={() => {
                  setConnectionFilter(tab.key);
                  setKindFilter(tab.key === 'pos_webhook' ? 'pos' : 'all');
                }}
                className={`px-3 py-1 rounded-lg text-xs font-semibold transition-colors ${
                  connectionFilter === tab.key
                    ? 'bg-white text-[#0B3B60] shadow-2xs'
                    : 'text-slate-500 hover:text-[#0B3B60]'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              handleSelectConnectionType('ip_cctv');
              setRegisterOpen(true);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-[#1A6B8E] text-[#0B3B60] hover:bg-[#1A6B8E]/10 text-xs font-semibold"
          >
            <Wifi className="w-3.5 h-3.5 text-[#1A6B8E]" />
            <span>Add IP CCTV (IP / RTSP)</span>
          </button>
          <button
            type="button"
            onClick={() => {
              handleSelectConnectionType('laptop_webcam');
              setRegisterOpen(true);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-300 text-[#0B3B60] hover:bg-slate-50 text-xs font-semibold"
          >
            <Laptop className="w-3.5 h-3.5 text-[#1A6B8E]" />
            <span>Add Laptop Webcam</span>
          </button>
          <button
            type="button"
            onClick={() => setRegisterOpen(true)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#1A6B8E] hover:bg-[#0B3B60] text-white text-xs font-semibold"
          >
            <Plus className="w-4 h-4" />
            <span>Register Device</span>
          </button>
        </div>
      </div>

      {autoConnectBanner && (
        <div
          className={`rounded-xl border px-4 py-3 text-xs flex items-center justify-between gap-3 ${
            autoConnectBanner.ok
              ? 'bg-emerald-50 border-emerald-200 text-emerald-950'
              : 'bg-amber-50 border-amber-200 text-amber-950'
          }`}
        >
          <div>
            <span className="font-bold font-mono mr-1.5">{autoConnectBanner.deviceCode}:</span>
            <span>{autoConnectBanner.message}</span>
          </div>
          <button
            type="button"
            onClick={() => setAutoConnectBanner(null)}
            className="font-semibold hover:underline shrink-0"
          >
            Dismiss
          </button>
        </div>
      )}

      {issuedCreds && (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-3 text-xs text-emerald-950 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="space-y-1.5">
            <p className="font-semibold flex items-center gap-1.5">
              <KeyRound className="w-3.5 h-3.5 text-emerald-700" />
              One-Time Credentials for <code>{issuedCreds.deviceCode}</code> ({formatConnectionMethodLabel(issuedCreds.connectionMethod)} — Status: Pending until connected):
            </p>
            {issuedCreds.registrationCode && (
              <code className="block font-mono bg-white border border-emerald-200 px-2.5 py-1 rounded select-all">
                DEVICE_ID={issuedCreds.deviceCode} | REGISTRATION_CODE={issuedCreds.registrationCode}
              </code>
            )}
            <code className="block font-mono bg-white border border-emerald-200 px-2.5 py-1 rounded select-all">
              X-Device-Token={issuedCreds.deviceToken}
            </code>
            {issuedCreds.connectionMethod === 'laptop_webcam_agent' && (
              <code className="block font-mono bg-white border border-emerald-200 px-2.5 py-1 rounded select-all">
                python BuildGuardAI_Hardware/ai_processing/webcam_live.py --camera-index {issuedCreds.cameraIndex ?? 0} --device-id {issuedCreds.deviceCode} --device-token {issuedCreds.deviceToken}
              </code>
            )}
          </div>
          <button
            type="button"
            onClick={() => setIssuedCreds(null)}
            className="font-semibold text-[#0B3B60] hover:underline shrink-0"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Unified Device Management Table */}
      <div className="rounded-2xl bg-white border border-slate-200 overflow-hidden shadow-2xs">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Camera className="w-4 h-4 text-[#1A6B8E]" />
            <h2 className="text-sm font-bold text-[#0B3B60]">Unified Hardware &amp; Edge Device Registry</h2>
          </div>
          <span className="text-[11px] font-medium text-slate-600 bg-slate-100 rounded px-2 py-0.5">
            {filteredDevices.length} Device(s)
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <th className="py-3 px-4">Device ID</th>
                <th className="py-3 px-4">Device Type</th>
                <th className="py-3 px-4">Connection Method</th>
                <th className="py-3 px-4">IP / Endpoint</th>
                <th className="py-3 px-4">Assigned Location</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Last Heartbeat</th>
                <th className="py-3 px-4">Camera Status</th>
                <th className="py-3 px-4">AI Processing</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {filteredDevices.length === 0 ? (
                <tr>
                  <td colSpan={10} className="py-8 px-5 text-center text-slate-500">
                    No hardware devices match the current filter. Click <strong>Register Device</strong> to onboard a Raspberry Pi, IP CCTV camera, or Laptop webcam.
                  </td>
                </tr>
              ) : (
                filteredDevices.map((dev) => {
                  const liveMeta = liveStatusMap[dev.id];
                  const effectiveStatus = liveMeta?.status || dev.status;
                  const camStatus = liveMeta?.camera_status || dev.cameraStatus || effectiveStatus;
                  const aiStatus = liveMeta?.ai_processing_status || dev.aiProcessingStatus || 'Pending';
                  const aiFps = liveMeta?.ai_fps ?? liveMeta?.health?.ai_fps ?? dev.aiFps;
                  const connMethod: HardwareConnectionMethod =
                    liveMeta?.connection_method ||
                    dev.connectionMethod ||
                    (dev.kind === 'pos' ? 'pos_webhook' : 'ip_cctv_stream');
                  const ipAddr = liveMeta?.ip_address || dev.ipAddress;
                  const isPrivate = liveMeta?.is_private_ip ?? dev.isPrivateIp ?? false;
                  const camIdx = liveMeta?.camera_index ?? dev.cameraIndex;
                  const lastHb = liveMeta?.last_heartbeat_at || liveMeta?.last_communication;

                  const badgeClass =
                    effectiveStatus === 'Online'
                      ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                      : effectiveStatus === 'Offline' || effectiveStatus === 'Error'
                      ? 'bg-rose-50 border-rose-200 text-rose-700'
                      : 'bg-amber-50 border-amber-200 text-amber-800';

                  return (
                    <tr key={dev.id} className="hover:bg-slate-50/70">
                      <td className="py-3.5 px-4 font-mono font-semibold text-[#0B3B60]">
                        {dev.id}
                        <div className="text-[11px] font-sans font-semibold text-slate-700 mt-0.5">
                          {dev.name}
                        </div>
                      </td>
                      <td className="py-3.5 px-4">
                        <p className="font-semibold text-[#0B3B60]">{dev.deviceType}</p>
                        <p className="text-[11px] text-slate-500">{dev.providerOrModel}</p>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-lg bg-slate-100 text-slate-700 font-medium text-[11px]">
                          {connMethod === 'raspberry_pi_agent' && <Cpu className="w-3 h-3 text-[#1A6B8E]" />}
                          {connMethod === 'ip_cctv_stream' && <Wifi className="w-3 h-3 text-[#1A6B8E]" />}
                          {connMethod === 'laptop_webcam_agent' && <Laptop className="w-3 h-3 text-[#1A6B8E]" />}
                          {connMethod === 'pos_webhook' && <CreditCard className="w-3 h-3 text-[#1A6B8E]" />}
                          {formatConnectionMethodLabel(connMethod)}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 font-mono text-[11px] text-slate-600">
                        {connMethod === 'ip_cctv_stream' ? (
                          <div>
                            <span>{ipAddr || 'Stream configured'}</span>
                            {isPrivate && (
                              <span className="block text-[10px] font-sans text-amber-700">
                                Private LAN ({liveMeta?.network_access_mode || dev.networkAccessMode || 'direct'})
                              </span>
                            )}
                          </div>
                        ) : connMethod === 'laptop_webcam_agent' ? (
                          <span>Webcam Index #{camIdx ?? 0}</span>
                        ) : (
                          <span className="font-sans text-slate-500">Outbound HTTPS</span>
                        )}
                      </td>
                      <td className="py-3.5 px-4 text-slate-700">
                        <p className="font-medium">{dev.locationName}</p>
                        <p className="text-[11px] text-slate-500">{dev.zone}</p>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${badgeClass}`}>
                          <ShieldAlert className="w-3 h-3" />
                          {effectiveStatus}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-slate-500">
                        {lastHb ? new Date(lastHb).toLocaleString() : dev.lastActive}
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="text-[11px] font-semibold text-slate-700">{camStatus}</span>
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="text-[11px] font-semibold text-[#0B3B60]">
                          {aiStatus}
                          {aiFps ? ` • ${aiFps} FPS` : ''}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => {
                              setModalDevice(dev);
                              setModalMode('view');
                            }}
                            className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-600"
                            title="View Device"
                          >
                            <Eye className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setModalDevice(dev);
                              setModalMode('connect');
                            }}
                            className="p-1.5 rounded-lg bg-[#1A6B8E] text-white hover:bg-[#0B3B60]"
                            title="Connect / Verify Stream"
                          >
                            <Plug className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setModalDevice(dev);
                              setModalMode('configure');
                            }}
                            className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-600"
                            title="Configure"
                          >
                            <Settings2 className="w-3.5 h-3.5" />
                          </button>
                          {backendMode === 'api' && !liveMeta?.is_demo && dev.kind !== 'pos' && (
                            <button
                              type="button"
                              onClick={async () => {
                                await backendApi.revokeDeviceToken(dev.id);
                                await refreshWorkspace();
                              }}
                              className="p-1.5 rounded-lg border border-rose-200 hover:bg-rose-50 text-rose-600"
                              title="Revoke Device Token"
                            >
                              <Ban className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* POS Summary note when filtered */}
      {posList.length > 0 && connectionFilter === 'pos_webhook' && (
        <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 text-xs text-slate-600 flex items-center justify-between">
          <span>Showing {posList.length} POS Webhook terminal(s) alongside unified hardware status.</span>
          <Link to="/dashboard/billing" className="font-semibold text-[#1A6B8E] hover:underline">
            Manage POS Integrations
          </Link>
        </div>
      )}

      {/* Register Device Modal */}
      <Modal
        open={registerOpen}
        onClose={() => setRegisterOpen(false)}
        title="Register Hardware Device"
        subtitle="Select the hardware connection method. Registration issues credentials as Pending until live verification succeeds."
      >
        <form onSubmit={handleRegister} className="space-y-4">
          {/* Device Connection Type Selector */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">
              Device Connection Type
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {(
                [
                  { id: 'raspberry_pi', label: 'Raspberry Pi', sub: 'Pi 5 AI Agent', icon: Cpu },
                  { id: 'ip_cctv', label: 'IP CCTV Camera', sub: 'RTSP Stream', icon: Wifi },
                  { id: 'laptop_webcam', label: 'Laptop / PC Webcam', sub: 'Local Camera Index', icon: Laptop },
                  { id: 'pos', label: 'POS Terminal', sub: 'Webhook API', icon: CreditCard },
                ] as const
              ).map((opt) => {
                const Icon = opt.icon;
                const active = selectorType === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => handleSelectConnectionType(opt.id)}
                    className={`rounded-xl border p-2.5 text-left transition-all ${
                      active
                        ? 'border-[#1A6B8E] bg-[#1A6B8E]/5 ring-1 ring-[#1A6B8E]'
                        : 'border-slate-200 hover:bg-slate-50'
                    }`}
                  >
                    <Icon className={`w-4 h-4 mb-1 ${active ? 'text-[#1A6B8E]' : 'text-slate-500'}`} />
                    <p className="text-xs font-bold text-[#0B3B60]">{opt.label}</p>
                    <p className="text-[10px] text-slate-500">{opt.sub}</p>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Device Display Name
              </label>
              <input
                type="text"
                required
                value={formState.name}
                onChange={(e) => setFormState({ ...formState, name: e.target.value })}
                className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Assigned Location
              </label>
              {locations.length === 0 ? (
                <div className="px-3 py-2 text-xs rounded-xl border border-amber-200 bg-amber-50 text-amber-900">
                  No locations yet.{' '}
                  <Link
                    to="/dashboard/locations"
                    onClick={() => setRegisterOpen(false)}
                    className="font-semibold underline"
                  >
                    Add a Location
                  </Link>
                </div>
              ) : (
                <select
                  value={formState.locationId}
                  onChange={(e) => setFormState({ ...formState, locationId: e.target.value })}
                  className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 bg-white outline-none"
                >
                  {locations.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name} ({l.city})
                    </option>
                  ))}
                </select>
              )}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Zone / Counter
              </label>
              <input
                type="text"
                required
                value={formState.zone}
                onChange={(e) => setFormState({ ...formState, zone: e.target.value })}
                className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Hardware / Model
              </label>
              <input
                type="text"
                required
                value={formState.hardwareModel}
                onChange={(e) => setFormState({ ...formState, hardwareModel: e.target.value })}
                className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 outline-none"
              />
            </div>
          </div>

          {/* Dynamic Fields by Connection Type */}
          {selectorType === 'raspberry_pi' && (
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 text-xs text-slate-600 space-y-1">
              <p className="font-semibold text-[#0B3B60]">Raspberry Pi Outbound Agent Registration</p>
              <p>
                No public IP or incoming port forwarding is needed. Registering generates a unique <code className="font-mono">BG-PI-xxx</code> ID, a one-time activation code, and a revocable HTTPS/WebSocket device token for your Pi agent.
              </p>
            </div>
          )}

          {selectorType === 'ip_cctv' && (
            <div className="space-y-3 rounded-xl bg-slate-50 border border-slate-200 p-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Camera IP Address
                  </label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. 10.228.78.157:8080 or 192.168.1.50"
                    value={formState.ipAddress}
                    onChange={(e) => {
                      const raw = e.target.value;
                      const trimmed = raw.trim();
                      let derivedStream = '';
                      if (trimmed) {
                        if (/^https?:\/\//i.test(trimmed)) {
                          const clean = trimmed.replace(/\/+$/, '');
                          derivedStream = clean.endsWith('/video') || clean.endsWith('/videofeed') ? clean : `${clean}/video`;
                        } else if (/^rtsp:\/\//i.test(trimmed)) {
                          derivedStream = trimmed;
                        } else if (trimmed.includes(':8080')) {
                          derivedStream = `http://${trimmed}/video`;
                        } else {
                          derivedStream = `rtsp://${trimmed}:554/stream1`;
                        }
                      }
                      setFormState((prev) => ({
                        ...prev,
                        ipAddress: raw,
                        rtspUrl: !rtspManuallyEdited && derivedStream ? derivedStream : prev.rtspUrl,
                      }));
                    }}
                    className="w-full px-3 py-2 text-xs font-mono rounded-xl border border-slate-200 bg-white outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Network Access Mode
                  </label>
                  <select
                    value={formState.networkAccessMode}
                    onChange={(e) =>
                      setFormState({
                        ...formState,
                        networkAccessMode: e.target.value as 'direct' | 'vpn_tunnel' | 'edge_gateway',
                      })
                    }
                    className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white outline-none"
                  >
                    <option value="direct">Direct (Same LAN / Public RTSP)</option>
                    <option value="vpn_tunnel">VPN Tunnel (WireGuard / OpenVPN)</option>
                    <option value="edge_gateway">On-Site Edge Gateway</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  RTSP Stream URL
                </label>
                <input
                  type="text"
                  required
                  placeholder="rtsp://192.168.1.50:554/stream1"
                  value={formState.rtspUrl}
                  onChange={(e) => {
                    setRtspManuallyEdited(true);
                    setFormState({ ...formState, rtspUrl: e.target.value });
                  }}
                  className="w-full px-3 py-2 text-xs font-mono rounded-xl border border-slate-200 bg-white outline-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Camera Username (optional)
                  </label>
                  <input
                    type="text"
                    value={formState.rtspUsername}
                    onChange={(e) => setFormState({ ...formState, rtspUsername: e.target.value })}
                    className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Camera Password (encrypted at rest)
                  </label>
                  <input
                    type="password"
                    value={formState.rtspPassword}
                    onChange={(e) => setFormState({ ...formState, rtspPassword: e.target.value })}
                    className="w-full px-3 py-2 text-xs rounded-xl border border-slate-200 bg-white outline-none"
                  />
                </div>
              </div>

              {(isPrivateIpHint(formState.ipAddress) || isPrivateIpHint(formState.rtspUrl)) && (
                <div className="rounded-lg bg-amber-50 border border-amber-200 p-2.5 text-[11px] text-amber-900 flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <span>
                    Private IP address detected. A cloud-hosted backend cannot reach private LAN IPs directly — use VPN Tunnel or Local Edge Gateway mode unless your AI server runs on the same LAN.
                  </span>
                </div>
              )}
            </div>
          )}

          {selectorType === 'laptop_webcam' && (
            <div className="space-y-3 rounded-xl bg-slate-50 border border-slate-200 p-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Local OS Camera Index
                </label>
                <input
                  type="number"
                  min={0}
                  max={16}
                  required
                  value={formState.cameraIndex}
                  onChange={(e) =>
                    setFormState({ ...formState, cameraIndex: Number(e.target.value) || 0 })
                  }
                  className="w-full px-3 py-2 text-xs font-mono rounded-xl border border-slate-200 bg-white outline-none"
                />
              </div>
              <p className="text-[11px] text-slate-600">
                After registration, start the local Python webcam agent on your laptop with the issued token. Video frames stream via authenticated WebSockets and events sync over HTTPS.
              </p>
            </div>
          )}

          {registerError && (
            <p className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
              {registerError}
            </p>
          )}
          <div className="flex justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={() => setRegisterOpen(false)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={registerBusy}
              className="px-4 py-2 rounded-xl bg-[#1A6B8E] hover:bg-[#0B3B60] text-white text-xs font-semibold disabled:opacity-50"
            >
              {registerBusy
                ? selectorType === 'ip_cctv'
                  ? 'Registering & Connecting Stream...'
                  : 'Registering...'
                : selectorType === 'ip_cctv'
                ? 'Save & Connect Camera'
                : 'Register Device'}
            </button>
          </div>
        </form>
      </Modal>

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
