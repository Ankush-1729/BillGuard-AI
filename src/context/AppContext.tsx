import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import {
  BillingInvoice,
  BusinessLocation,
  DateRangeKey,
  ManagedDevice,
  NotificationItem,
  PosTransaction,
  TeamMember,
} from '../types';
import {
  ApiError,
  AuthTokenPayload,
  BackendAnalyticsSummary,
  BackendPosIntegration,
  backendApi,
  getStoredTokens,
  setStoredTokens,
} from '../services/apiClient';

interface DemoUser {
  name: string;
  email: string;
  company: string;
  role: string;
  approvalStatus?: string;
  subscriptionStatus?: string;
}

interface BillingState {
  planName: string;
  monthlyPriceInr: number;
  maxLocations: number;
  maxCameras: number;
  registeredLocations: number;
  registeredCameras: number;
  connectedCameras: number;
  invoices: BillingInvoice[];
}

interface AppContextValue {
  isAuthenticated: boolean;
  backendMode: 'api' | 'offline';
  apiError: string | null;
  user: DemoUser;
  loginWithApi: (email: string, password: string) => Promise<void>;
  registerWithApi: (payload: {
    fullName: string;
    email: string;
    password: string;
    companyName: string;
    planName?: string;
  }) => Promise<{
    requiresApproval: boolean;
    message?: string | null;
    approvalStatus?: string;
    subscriptionStatus?: string;
  }>;
  logout: () => void;
  selectedLocationId: string;
  setSelectedLocationId: (id: string) => void;
  dateRange: DateRangeKey;
  setDateRange: (range: DateRangeKey) => void;
  locations: BusinessLocation[];
  defaultOrgId: number | null;
  refreshWorkspace: () => Promise<void>;
  addLocation: (loc: Omit<BusinessLocation, 'id'>) => Promise<void>;
  devices: ManagedDevice[];
  addDevice: (device: ManagedDevice & { rtspUrl?: string }) => Promise<string | null>;
  updateDevice: (id: string, patch: Partial<ManagedDevice>) => void;
  posIntegrations: BackendPosIntegration[];
  connectPosIntegration: (payload: {
    locationId: string;
    terminalLabel: string;
    providerName: string;
    apiKey?: string;
    webhookSecret?: string;
  }) => Promise<void>;
  syncPosIntegration: (integrationId: number) => Promise<void>;
  transactions: PosTransaction[];
  teamMembers: TeamMember[];
  addTeamMember: (member: Omit<TeamMember, 'id' | 'status' | 'lastSeen'>) => Promise<void>;
  billingState: BillingState;
  backendAnalytics: BackendAnalyticsSummary | null;
  wsStatus: 'connected' | 'connecting' | 'reconnecting' | 'disconnected';
  liveRevision: number;
  lastCameraEvent: Record<string, any> | null;
  openFaultAlertsCount: number;
  notifications: NotificationItem[];
  markAllNotificationsRead: () => void;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

const EMPTY_USER: DemoUser = {
  name: '',
  email: '',
  company: '',
  role: '',
};

const EMPTY_BILLING: BillingState = {
  planName: '—',
  monthlyPriceInr: 0,
  maxLocations: 0,
  maxCameras: 0,
  registeredLocations: 0,
  registeredCameras: 0,
  connectedCameras: 0,
  invoices: [],
};

function mapBackendDeviceStatus(status: string): ManagedDevice['status'] {
  if (status === 'Online') return 'Online';
  if (status === 'Offline') return 'Offline';
  if (status === 'Error') return 'Error';
  return 'Pending';
}

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(() => {
    return Boolean(getStoredTokens().accessToken);
  });
  const [backendMode, setBackendMode] = useState<'api' | 'offline'>('offline');
  const [apiError, setApiError] = useState<string | null>(null);
  const [user, setUser] = useState<DemoUser>(EMPTY_USER);
  const [selectedLocationId, setSelectedLocationId] = useState<string>('all');
  const [dateRange, setDateRange] = useState<DateRangeKey>('today');
  const [locations, setLocations] = useState<BusinessLocation[]>([]);
  const [defaultOrgId, setDefaultOrgId] = useState<number | null>(null);
  const [devices, setDevices] = useState<ManagedDevice[]>([]);
  const [posIntegrations, setPosIntegrations] = useState<BackendPosIntegration[]>([]);
  const [transactions, setTransactions] = useState<PosTransaction[]>([]);
  const [teamMembers, setTeamMembers] = useState<TeamMember[]>([]);
  const [billingState, setBillingState] = useState<BillingState>(EMPTY_BILLING);
  const [backendAnalytics, setBackendAnalytics] = useState<BackendAnalyticsSummary | null>(null);
  const [wsStatus, setWsStatus] = useState<'connected' | 'connecting' | 'reconnecting' | 'disconnected'>('disconnected');
  const [liveRevision, setLiveRevision] = useState(0);
  const [lastCameraEvent, setLastCameraEvent] = useState<Record<string, any> | null>(null);
  const [openFaultAlertsCount, setOpenFaultAlertsCount] = useState(0);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const wsRetryTimerRef = useRef<number | null>(null);

  const applyUserFromAuth = (authUser: AuthTokenPayload['user']) => {
    setUser({
      name: authUser.full_name,
      email: authUser.email,
      company: authUser.account_name,
      role: authUser.role.replace(/_/g, ' '),
      approvalStatus: authUser.approval_status,
      subscriptionStatus: authUser.subscription_status,
    });
  };

  const hydrateFromBackend = useCallback(
    async (locId = selectedLocationId, range = dateRange) => {
      try {
        const [orgs, locs, devs, posList, txns, team, billing, summary] = await Promise.all([
          backendApi.listOrganizations(),
          backendApi.listLocations(),
          backendApi.listDevices(),
          backendApi.listPosIntegrations(),
          backendApi.listTransactions(),
          backendApi.listTeam(),
          backendApi.getBilling(),
          backendApi.getDashboardSummary(locId, range),
        ]);

        setBackendMode('api');
        setApiError(null);
        setDefaultOrgId(orgs[0]?.id ?? null);

        // Map backend locations
        const mappedLocations: BusinessLocation[] = locs.map((l) => ({
          id: String(l.id),
          name: l.name,
          industry: (l.industry as BusinessLocation['industry']) || 'Retail',
          city: l.city,
          address: l.address,
          pincode: l.pincode,
          camerasCount: l.cameras_count,
          posTerminalsCount: l.pos_terminals_count,
          visitorsToday: Math.round(summary.total_visitors / Math.max(1, locs.length)),
          salesToday: Math.round(summary.total_sales / Math.max(1, locs.length)),
          transactionsToday: Math.round(summary.transaction_count / Math.max(1, locs.length)),
          occupancyCurrent: Math.round(summary.current_occupancy / Math.max(1, locs.length)),
          occupancyCapacity: l.occupancy_capacity,
        }));
        setLocations(mappedLocations);

        // Map backend devices + POS integrations into unified Device Connection cards
        const camDevices: ManagedDevice[] = devs.map((d) => ({
          id: d.device_code,
          name: d.name,
          kind: d.kind === 'pos' ? 'pos' : 'camera',
          deviceType: d.device_type,
          connectionMethod: d.connection_method,
          ipAddress: d.ip_address ?? null,
          networkAccessMode: d.network_access_mode ?? null,
          cameraIndex: d.camera_index ?? null,
          isPrivateIp: d.is_private_ip ?? false,
          hasStreamConfigured: d.has_stream_configured ?? false,
          maskedStreamEndpoint: d.masked_stream_endpoint ?? null,
          cameraStatus: d.camera_status || d.status,
          aiProcessingStatus: d.ai_processing_status || d.status,
          aiFps: d.ai_fps ?? null,
          providerOrModel: d.hardware_model || d.model_name || 'AI Vision Device',
          locationId: String(d.location_id),
          locationName: d.location_name,
          zone: d.zone || 'Main Entrance',
          status: mapBackendDeviceStatus(d.status),
          healthLabel: d.status === 'Online' ? 'Online' : d.status,
          lastActive: d.last_heartbeat_at
            ? new Date(d.last_heartbeat_at).toLocaleString()
            : 'Awaiting live heartbeat',
          ipOrEndpoint:
            d.masked_stream_endpoint ||
            d.ip_address ||
            (d.camera_index !== null && d.camera_index !== undefined
              ? `Local Webcam Index ${d.camera_index}`
              : 'Edge Agent HTTPS/WS'),
          notes: d.installation_notes || `Connection: ${d.connection_method} • Status: ${d.status}`,
        }));

        const posDevices: ManagedDevice[] = posList.map((p) => ({
          id: p.terminal_code,
          name: p.terminal_label,
          kind: 'pos',
          deviceType: 'POS Terminal',
          providerOrModel: p.provider_name,
          locationId: String(p.location_id),
          locationName: p.location_name,
          zone: p.terminal_label,
          status: mapBackendDeviceStatus(p.status),
          healthLabel: p.status,
          lastActive: p.last_synced_at
            ? new Date(p.last_synced_at).toLocaleString()
            : 'Awaiting webhook/sync',
          ipOrEndpoint: `POST /api/v1/pos/webhook/${p.id}`,
          notes: `${p.provider_name} • Today: ₹${p.sales_today.toLocaleString('en-IN')}`,
        }));

        setDevices([...camDevices, ...posDevices]);
        setPosIntegrations(posList);

        setTransactions(
          txns.slice(0, 30).map((t) => ({
            id: t.external_tx_id,
            posSource: t.terminal_label.includes('2') ? 'POS 2' : 'POS 1',
            providerName: t.provider_name,
            locationId: String(t.location_id),
            timestamp: new Date(t.occurred_at).toISOString().slice(0, 16).replace('T', ' '),
            sortTimestamp: Math.floor(new Date(t.occurred_at).getTime() / 1000),
            amount: t.net_amount,
            paymentMethod: (t.payment_method as PosTransaction['paymentMethod']) || 'UPI',
            status:
              t.status === 'completed'
                ? 'Completed'
                : t.status === 'pending'
                ? 'Pending'
                : 'Refunded',
          }))
        );

        setTeamMembers(
          team.map((m) => ({
            id: String(m.id),
            name: m.full_name,
            email: m.email,
            role: (m.role as TeamMember['role']) || 'Store Analyst',
            locationAccess:
              m.allowed_location_ids && m.allowed_location_ids.length > 0
                ? `${m.allowed_location_ids.length} Location(s)`
                : `All Locations (${locs.length})`,
            status: m.status === 'Active' ? 'Active' : 'Invited',
            lastSeen: m.has_reference_photos ? '3/3 Angles Enrolled' : 'Active in workspace',
            photos: m.reference_photos
              ? {
                  front: m.reference_photos.front || '',
                  left: m.reference_photos.left || '',
                  right: m.reference_photos.right || '',
                }
              : undefined,
          }))
        );

        setBillingState({
          planName: billing.subscription.plan_name,
          monthlyPriceInr: billing.subscription.monthly_price_inr,
          maxLocations: billing.subscription.max_locations,
          maxCameras: billing.subscription.max_cameras,
          registeredLocations: billing.usage.registered_locations,
          registeredCameras: billing.usage.registered_cameras,
          connectedCameras: billing.usage.connected_cameras,
          invoices: billing.invoices.map((inv) => ({
            id: inv.id,
            date: inv.date,
            period: inv.period,
            amount: inv.amount,
            status: inv.status === 'Paid' ? 'Paid' : 'Demo Invoice',
            plan: inv.plan,
          })),
        });

        setBackendAnalytics(summary);

        try {
          const hospSummary = await backendApi.getHospitalitySummary(locId);
          setOpenFaultAlertsCount(hospSummary.open_alerts);
          if (hospSummary.open_alerts > 0) {
            const alerts = await backendApi.listFaultAlerts({ locationId: locId, status: 'open' });
            setNotifications((prev) => {
              const existingIds = new Set(prev.map((n) => n.id));
              const incoming: NotificationItem[] = alerts
                .slice(0, 6)
                .filter((a) => !existingIds.has(a.alert_code))
                .map((a) => ({
                  id: a.alert_code,
                  title: a.title,
                  description: a.summary,
                  time: new Date(a.detected_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
                  type: a.severity === 'critical' ? 'warning' : 'info',
                  unread: true,
                }));
              return [...incoming, ...prev].slice(0, 15);
            });
          }
        } catch {
          // keep hospitality optional if offline
        }
      } catch (err) {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          setStoredTokens(null, null);
          setIsAuthenticated(false);
          setUser(EMPTY_USER);
        }
        setBackendMode('offline');
        setApiError(err instanceof Error ? err.message : 'Unable to reach backend API.');
      }
    },
    [selectedLocationId, dateRange]
  );

  // Auto-restore session from backend on mount if JWT exists
  useEffect(() => {
    const { accessToken } = getStoredTokens();
    if (accessToken) {
      backendApi
        .me()
        .then((u) => {
          applyUserFromAuth(u);
          setIsAuthenticated(true);
          return hydrateFromBackend();
        })
        .catch(() => {
          setStoredTokens(null, null);
          setIsAuthenticated(false);
          setBackendMode('offline');
        });
    }
  }, [hydrateFromBackend]);

  // Re-fetch analytics when location or dateRange changes in API mode
  useEffect(() => {
    if (backendMode === 'api' && getStoredTokens().accessToken) {
      backendApi
        .getDashboardSummary(selectedLocationId, dateRange)
        .then(setBackendAnalytics)
        .catch(() => {});
    }
  }, [backendMode, selectedLocationId, dateRange]);

  // Persistent authenticated WebSocket for real-time updates (with SSE/polling fallback)
  useEffect(() => {
    if (backendMode !== 'api' || !isAuthenticated) {
      setWsStatus('disconnected');
      return;
    }

    let cancelled = false;
    let ws: WebSocket | null = null;
    let es: EventSource | null = null;
    let pingTimer: number | null = null;
    let pollTimer: number | null = null;
    let retryAttempt = 0;

    const handleIncomingEvent = (raw: string) => {
      try {
        const msg = JSON.parse(raw);
        const type = msg?.type;
        if (!type || type === 'ping' || type === 'pong' || type === 'connected') return;

        if (type === 'camera_event' && msg.data) {
          setLastCameraEvent(msg.data);
        }
        if (
          type === 'occupancy_update' ||
          type === 'camera_event' ||
          type === 'device_status' ||
          type === 'device_health' ||
          type === 'video_ready' ||
          type === 'video_offline' ||
          type === 'fault_alert'
        ) {
          setLiveRevision((r) => r + 1);
        }
        if (type === 'fault_alert' && msg.data) {
          const fa = msg.data;
          const notifType: NotificationItem['type'] = fa.severity === 'critical' ? 'warning' : 'info';
          setOpenFaultAlertsCount((c) => c + 1);
          setNotifications((prev) =>
            [
              {
                id: String(fa.alert_code || `ALT-${Date.now()}`),
                title: String(fa.title || 'BillGuard Fault Alert'),
                description: String(fa.summary || 'Discrepancy detected between CCTV & Booking Register.'),
                time: 'Just now',
                type: notifType,
                unread: true,
              },
              ...prev.filter((p) => p.id !== fa.alert_code),
            ].slice(0, 15)
          );
        }
        if (type === 'occupancy_update' || type === 'camera_event') {
          backendApi
            .getDashboardSummary(selectedLocationId, dateRange)
            .then(setBackendAnalytics)
            .catch(() => {});
        }
        if (type === 'device_status') {
          hydrateFromBackend(selectedLocationId, dateRange);
        }
      } catch {
        // ignore malformed frames
      }
    };

    const startFallbackSseAndPolling = () => {
      if (cancelled || es) return;
      const sseUrl = backendApi.getLiveStreamUrl(selectedLocationId);
      if (sseUrl && typeof EventSource !== 'undefined') {
        es = new EventSource(sseUrl);
        es.onopen = () => {
          if (!cancelled) setWsStatus('connected');
        };
        es.onmessage = (evt) => handleIncomingEvent(evt.data);
        es.onerror = () => {
          if (!cancelled) setWsStatus('reconnecting');
        };
      }
      pollTimer = window.setInterval(() => {
        setLiveRevision((r) => r + 1);
        backendApi
          .getDashboardSummary(selectedLocationId, dateRange)
          .then(setBackendAnalytics)
          .catch(() => {});
      }, 6000);
    };

    const connectWs = () => {
      if (cancelled) return;
      const wsUrl = backendApi.getDashboardWsUrl(selectedLocationId);
      if (!wsUrl || typeof WebSocket === 'undefined') {
        startFallbackSseAndPolling();
        return;
      }

      setWsStatus(retryAttempt > 0 ? 'reconnecting' : 'connecting');
      ws = new WebSocket(wsUrl);

      ws.onopen = () => {
        if (cancelled) return;
        retryAttempt = 0;
        setWsStatus('connected');
        if (pingTimer) window.clearInterval(pingTimer);
        pingTimer = window.setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'ping' }));
          }
        }, 25000);
      };

      ws.onmessage = (evt) => {
        if (typeof evt.data === 'string') {
          handleIncomingEvent(evt.data);
        }
      };

      ws.onerror = () => {
        // handled in onclose
      };

      ws.onclose = () => {
        if (pingTimer) {
          window.clearInterval(pingTimer);
          pingTimer = null;
        }
        if (cancelled) return;
        retryAttempt += 1;
        setWsStatus('reconnecting');
        if (retryAttempt >= 3) {
          startFallbackSseAndPolling();
        }
        const delayMs = Math.min(15000, 1000 * Math.pow(2, Math.min(retryAttempt - 1, 4)));
        wsRetryTimerRef.current = window.setTimeout(connectWs, delayMs);
      };
    };

    connectWs();

    return () => {
      cancelled = true;
      if (wsRetryTimerRef.current) {
        window.clearTimeout(wsRetryTimerRef.current);
        wsRetryTimerRef.current = null;
      }
      if (pingTimer) window.clearInterval(pingTimer);
      if (pollTimer) window.clearInterval(pollTimer);
      if (es) es.close();
      if (ws) ws.close();
      setWsStatus('disconnected');
    };
  }, [backendMode, isAuthenticated, selectedLocationId, dateRange, hydrateFromBackend]);

  const loginWithApi = async (email: string, password: string) => {
    setApiError(null);
    const res = await backendApi.login({ email, password });
    setStoredTokens(res.access_token, res.refresh_token);
    applyUserFromAuth(res.user);
    setIsAuthenticated(true);
    await hydrateFromBackend();
  };

  const registerWithApi = async (payload: {
    fullName: string;
    email: string;
    password: string;
    companyName: string;
    planName?: string;
  }) => {
    setApiError(null);
    const res = await backendApi.register({
      full_name: payload.fullName,
      email: payload.email,
      password: payload.password,
      company_name: payload.companyName,
      plan_name: payload.planName || 'Starter',
    });
    if (res.requires_approval || !res.access_token || !res.refresh_token) {
      setStoredTokens(null, null);
      setIsAuthenticated(false);
      return {
        requiresApproval: true,
        message: res.message,
        approvalStatus: res.approval_status || 'pending',
        subscriptionStatus: res.subscription_status || 'pending',
      };
    }
    setStoredTokens(res.access_token, res.refresh_token);
    applyUserFromAuth(res.user);
    setIsAuthenticated(true);
    await hydrateFromBackend();
    return {
      requiresApproval: false,
      message: res.message,
      approvalStatus: res.approval_status || 'approved',
      subscriptionStatus: res.subscription_status || 'active',
    };
  };

  const logout = () => {
    if (backendMode === 'api' && getStoredTokens().accessToken) {
      backendApi.logout().catch(() => {});
    }
    setStoredTokens(null, null);
    localStorage.removeItem('billguard_demo_auth');
    setIsAuthenticated(false);
    setUser(EMPTY_USER);
    setLocations([]);
    setDevices([]);
    setPosIntegrations([]);
    setTransactions([]);
    setTeamMembers([]);
    setBillingState(EMPTY_BILLING);
    setBackendAnalytics(null);
    setNotifications([]);
    setBackendMode('offline');
  };

  const addLocation = async (loc: Omit<BusinessLocation, 'id'>) => {
    if (backendMode === 'api') {
      let orgId = defaultOrgId;
      if (!orgId) {
        const orgs = await backendApi.listOrganizations();
        orgId = orgs[0]?.id ?? null;
        if (orgId) setDefaultOrgId(orgId);
      }
      if (!orgId) {
        throw new Error('No organization found for this account.');
      }
      await backendApi.createLocation({
        organization_id: orgId,
        name: loc.name,
        industry: loc.industry,
        city: loc.city,
        address: loc.address,
        pincode: loc.pincode?.trim() || undefined,
        occupancy_capacity: loc.occupancyCapacity,
      });
      await hydrateFromBackend();
      return;
    }
    const newLoc: BusinessLocation = {
      ...loc,
      id: `loc-${Date.now().toString().slice(-4)}`,
    };
    setLocations((prev) => [...prev, newLoc]);
  };

  const addDevice = async (
    device: ManagedDevice & { rtspUrl?: string }
  ): Promise<string | null> => {
    if (backendMode === 'api' && /^\d+$/.test(device.locationId)) {
      const res = await backendApi.registerDevice({
        location_id: Number(device.locationId),
        name: device.name,
        kind: device.kind,
        device_type: device.deviceType,
        zone: device.zone,
        model_name: device.providerOrModel,
        rtsp_url: device.rtspUrl || device.ipOrEndpoint,
      });
      await hydrateFromBackend();
      return res.device_token;
    }
    setDevices((prev) => [device, ...prev]);
    return null;
  };

  const updateDevice = (id: string, patch: Partial<ManagedDevice>) => {
    setDevices((prev) =>
      prev.map((d) => (d.id === id ? { ...d, ...patch } : d))
    );
  };

  const connectPosIntegration = async (payload: {
    locationId: string;
    terminalLabel: string;
    providerName: string;
    apiKey?: string;
    webhookSecret?: string;
  }) => {
    if (backendMode === 'api' && /^\d+$/.test(payload.locationId)) {
      await backendApi.connectPos({
        location_id: Number(payload.locationId),
        terminal_label: payload.terminalLabel,
        provider_name: payload.providerName,
        credentials: payload.apiKey ? { api_key: payload.apiKey } : undefined,
        webhook_secret: payload.webhookSecret,
      });
      await hydrateFromBackend();
    }
  };

  const syncPosIntegration = async (integrationId: number) => {
    if (backendMode === 'api') {
      await backendApi.syncPos(integrationId);
      await hydrateFromBackend();
    }
  };

  const addTeamMember = async (member: Omit<TeamMember, 'id' | 'status' | 'lastSeen'>) => {
    if (backendMode === 'api') {
      const roleMap: Record<string, string> = {
        Owner: 'customer_account_owner',
        'Operations Manager': 'regional_manager',
        'Store Analyst': 'location_manager',
        'IT Integrator': 'organization_admin',
      };
      await backendApi.addTeamMember({
        full_name: member.name,
        email: member.email,
        role: roleMap[member.role] || 'location_manager',
        reference_photos: member.photos ? { ...member.photos } : undefined,
      });
      await hydrateFromBackend();
      return;
    }
    setTeamMembers((prev) => [
      {
        ...member,
        id: `usr-${Date.now().toString().slice(-4)}`,
        status: 'Active',
        lastSeen: 'Added just now (Demo)',
      },
      ...prev,
    ]);
  };

  const markAllNotificationsRead = () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, unread: false })));
  };

  return (
    <AppContext.Provider
      value={{
        isAuthenticated,
        backendMode,
        apiError,
        user,
        loginWithApi,
        registerWithApi,
        logout,
        selectedLocationId,
        setSelectedLocationId,
        dateRange,
        setDateRange,
        locations,
        defaultOrgId,
        refreshWorkspace: () => hydrateFromBackend(),
        addLocation,
        devices,
        addDevice,
        updateDevice,
        posIntegrations,
        connectPosIntegration,
        syncPosIntegration,
        transactions,
        teamMembers,
        addTeamMember,
        billingState,
        backendAnalytics,
        wsStatus,
        liveRevision,
        lastCameraEvent,
        openFaultAlertsCount,
        notifications,
        markAllNotificationsRead,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error('useAppContext must be used inside AppProvider');
  }
  return ctx;
}
