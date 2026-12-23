import { DateRangeKey, HourlyMetric, DailyTrendMetric } from '../types';

export const API_CONFIG = {
  baseUrl: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1',
};

const ACCESS_KEY = 'billguard_access_token';
const REFRESH_KEY = 'billguard_refresh_token';

export function getStoredTokens() {
  return {
    accessToken: localStorage.getItem(ACCESS_KEY),
    refreshToken: localStorage.getItem(REFRESH_KEY),
  };
}

export function setStoredTokens(accessToken: string | null, refreshToken: string | null) {
  if (accessToken) localStorage.setItem(ACCESS_KEY, accessToken);
  else localStorage.removeItem(ACCESS_KEY);
  if (refreshToken) localStorage.setItem(REFRESH_KEY, refreshToken);
  else localStorage.removeItem(REFRESH_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function refreshAccessToken(): Promise<string | null> {
  const { refreshToken } = getStoredTokens();
  if (!refreshToken) return null;
  try {
    const res = await fetch(`${API_CONFIG.baseUrl}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!res.ok) {
      setStoredTokens(null, null);
      return null;
    }
    const data = await res.json();
    setStoredTokens(data.access_token, data.refresh_token);
    return data.access_token as string;
  } catch {
    return null;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true
): Promise<T> {
  const { accessToken } = getStoredTokens();
  const headers: Record<string, string> = {
    ...(options.body ? { 'Content-Type': 'application/json' } : {}),
    ...((options.headers as Record<string, string>) || {}),
  };
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const res = await fetch(`${API_CONFIG.baseUrl}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 401 && retryOn401) {
    const newAccess = await refreshAccessToken();
    if (newAccess) {
      return apiFetch<T>(path, options, false);
    }
  }

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) detail = String(errBody.detail);
    } catch {
      // ignore json parse errors
    }
    throw new ApiError(detail, res.status);
  }

  return (await res.json()) as T;
}

export interface AuthTokenPayload {
  access_token: string | null;
  refresh_token: string | null;
  token_type: string;
  requires_approval?: boolean;
  approval_status?: string;
  subscription_status?: string;
  message?: string | null;
  user: {
    id: number;
    email: string;
    full_name: string;
    account_id: number;
    account_name: string;
    role: string;
    approval_status?: string;
    subscription_status?: string;
    allowed_location_ids?: number[] | null;
  };
}

export interface BackendLocation {
  id: number;
  account_id: number;
  organization_id: number;
  name: string;
  industry: string;
  city: string;
  address: string;
  pincode?: string | null;
  timezone: string;
  occupancy_capacity: number;
  cameras_count: number;
  pos_terminals_count: number;
}

export interface BackendDevice {
  id: number;
  device_code: string;
  camera_id?: number | null;
  camera_code?: string | null;
  name: string;
  kind: 'camera' | 'pos' | 'raspberry_pi' | 'laptop_webcam';
  device_type: string;
  connection_method: 'raspberry_pi_agent' | 'ip_cctv_stream' | 'laptop_webcam_agent' | 'pos_webhook';
  ip_address?: string | null;
  network_access_mode?: 'direct' | 'vpn_tunnel' | 'edge_gateway' | null;
  camera_index?: number | null;
  is_private_ip?: boolean;
  has_stream_configured?: boolean;
  masked_stream_endpoint?: string | null;
  hardware_model?: string | null;
  installation_notes?: string | null;
  location_id: number;
  location_name: string;
  zone?: string | null;
  model_name?: string | null;
  status: string;
  camera_status?: string;
  ai_processing_status?: string;
  ai_fps?: number | null;
  is_demo: boolean;
  activated_at?: string | null;
  last_heartbeat_at?: string | null;
  created_at: string;
}

export interface BackendPosIntegration {
  id: number;
  terminal_code: string;
  terminal_label: string;
  provider_name: string;
  location_id: number;
  location_name: string;
  status: string;
  is_demo: boolean;
  last_synced_at?: string | null;
  sales_today: number;
  transactions_today: number;
}

export interface BackendPosTransaction {
  id: number;
  external_tx_id: string;
  integration_id: number;
  terminal_label: string;
  provider_name: string;
  location_id: number;
  gross_amount: number;
  refunded_amount: number;
  net_amount: number;
  currency: string;
  payment_method: string;
  status: string;
  is_demo: boolean;
  occurred_at: string;
}

export interface BackendTeamMember {
  id: number;
  user_id: number;
  full_name: string;
  email: string;
  role: string;
  allowed_location_ids?: number[] | null;
  status: string;
  has_reference_photos: boolean;
  reference_photos?: Record<string, string> | null;
}

export interface BackendAnalyticsSummary {
  range: string;
  timezone: string;
  is_demo_data: boolean;
  has_live_camera?: boolean;
  has_live_pos?: boolean;
  total_visitors: number;
  total_entries: number;
  total_exits: number;
  current_occupancy: number;
  total_sales: number;
  transaction_count: number;
  avg_transaction_value: number;
  sales_per_visitor: number;
  transactions_per_visitor: number;
  peak_window: string;
  pos_breakdown: Array<{
    integration_id: number;
    terminal_code: string;
    terminal_label: string;
    provider_name: string;
    sales: number;
    transactions: number;
    status: string;
    is_demo: boolean;
  }>;
  hourly: HourlyMetric[];
  daily: DailyTrendMetric[];
  methodology_note: string;
}

export const backendApi = {
  register: (payload: {
    full_name: string;
    email: string;
    password: string;
    company_name: string;
    industry?: string;
    plan_name?: string;
  }) =>
    apiFetch<AuthTokenPayload>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  login: (payload: { email: string; password: string }) =>
    apiFetch<AuthTokenPayload>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  demoLogin: () =>
    apiFetch<AuthTokenPayload>('/auth/demo-login', {
      method: 'POST',
    }),

  logout: () =>
    apiFetch<{ message: string }>('/auth/logout', { method: 'POST' }),

  forgotPassword: (email: string) =>
    apiFetch<{ message: string; dev_reset_token?: string }>('/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),

  resetPassword: (token: string, new_password: string) =>
    apiFetch<{ message: string }>('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({ token, new_password }),
    }),

  me: () => apiFetch<AuthTokenPayload['user']>('/auth/me'),

  listOrganizations: () =>
    apiFetch<Array<{ id: number; name: string; industry: string }>>('/organizations'),

  listLocations: () => apiFetch<BackendLocation[]>('/locations'),

  createLocation: (payload: {
    organization_id: number;
    name: string;
    industry: string;
    city: string;
    address: string;
    pincode?: string;
    timezone?: string;
    occupancy_capacity?: number;
  }) =>
    apiFetch<BackendLocation>('/locations', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listDevices: () => apiFetch<BackendDevice[]>('/devices'),

  registerDevice: (payload: {
    location_id: number;
    name: string;
    kind: 'camera' | 'pos' | 'raspberry_pi' | 'laptop_webcam';
    connection_method?: 'raspberry_pi_agent' | 'ip_cctv_stream' | 'laptop_webcam_agent' | 'pos_webhook';
    device_type: string;
    hardware_model?: string;
    installation_notes?: string;
    zone: string;
    model_name: string;
    ip_address?: string;
    network_access_mode?: 'direct' | 'vpn_tunnel' | 'edge_gateway';
    camera_index?: number;
    rtsp_url?: string;
    rtsp_username?: string;
    rtsp_password?: string;
  }) =>
    apiFetch<{ device: BackendDevice; registration_code: string; device_token: string }>('/devices/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateDeviceConfig: (
    deviceCode: string,
    payload: {
      name?: string;
      zone?: string;
      ip_address?: string;
      network_access_mode?: 'direct' | 'vpn_tunnel' | 'edge_gateway';
      camera_index?: number;
      rtsp_url?: string;
      rtsp_username?: string;
      rtsp_password?: string;
      installation_notes?: string;
    }
  ) =>
    apiFetch<BackendDevice>(`/devices/${encodeURIComponent(deviceCode)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  verifyDeviceStream: (deviceCode: string) =>
    apiFetch<{
      device_code: string;
      reachable: boolean;
      status: string;
      camera_status: string;
      is_private_ip: boolean;
      network_access_mode?: string | null;
      host?: string | null;
      width?: number | null;
      height?: number | null;
      latency_ms?: number | null;
      detail: string;
    }>(`/devices/${encodeURIComponent(deviceCode)}/verify-stream`, {
      method: 'POST',
    }),

  startDeviceStream: (deviceCode: string) =>
    apiFetch<{
      device_code: string;
      running: boolean;
      status: string;
      camera_status: string;
      ai_processing_status: string;
      fps?: number | null;
      detail: string;
    }>(`/devices/${encodeURIComponent(deviceCode)}/stream/start`, {
      method: 'POST',
    }),

  stopDeviceStream: (deviceCode: string) =>
    apiFetch<{
      device_code: string;
      running: boolean;
      status: string;
      camera_status: string;
      ai_processing_status: string;
      fps?: number | null;
      detail: string;
    }>(`/devices/${encodeURIComponent(deviceCode)}/stream/stop`, {
      method: 'POST',
    }),

  revokeDeviceToken: (deviceCode: string) =>
    apiFetch<{ message: string; device_code: string }>(`/devices/${encodeURIComponent(deviceCode)}/revoke`, {
      method: 'POST',
    }),

  getLiveOccupancy: (locationId?: string) => {
    const q = locationId && locationId !== 'all' ? `?location_id=${encodeURIComponent(locationId)}` : '';
    return apiFetch<any>(`/dashboard/live-occupancy${q}`);
  },

  getVisitorSummary: (locationId?: string) => {
    const q = locationId && locationId !== 'all' ? `?location_id=${encodeURIComponent(locationId)}` : '';
    return apiFetch<any>(`/dashboard/visitor-summary${q}`);
  },

  getDeviceStatus: (locationId?: string) => {
    const q = locationId && locationId !== 'all' ? `?location_id=${encodeURIComponent(locationId)}` : '';
    return apiFetch<any>(`/dashboard/device-status${q}`);
  },

  getLiveStreamUrl: (locationId?: string): string | null => {
    const { accessToken } = getStoredTokens();
    if (!accessToken) return null;
    const locParam =
      locationId && locationId !== 'all' && /^\d+$/.test(locationId)
        ? `&location_id=${encodeURIComponent(locationId)}`
        : '';
    return `${API_CONFIG.baseUrl}/dashboard/live-stream?token=${encodeURIComponent(accessToken)}${locParam}`;
  },

  getDashboardWsUrl: (locationId?: string): string | null => {
    const { accessToken } = getStoredTokens();
    if (!accessToken) return null;
    const wsBase = API_CONFIG.baseUrl.replace(/^http/i, 'ws');
    const locParam =
      locationId && locationId !== 'all' && /^\d+$/.test(locationId)
        ? `&location_id=${encodeURIComponent(locationId)}`
        : '';
    return `${wsBase}/ws/dashboard?token=${encodeURIComponent(accessToken)}${locParam}`;
  },

  getCameraStreamWsUrl: (deviceCode: string): string | null => {
    const { accessToken } = getStoredTokens();
    if (!accessToken || !deviceCode) return null;
    const wsBase = API_CONFIG.baseUrl.replace(/^http/i, 'ws');
    return `${wsBase}/ws/camera/stream/${encodeURIComponent(deviceCode)}?token=${encodeURIComponent(accessToken)}`;
  },

  getWebRtcSignalingWsUrl: (deviceCode: string): string | null => {
    const { accessToken } = getStoredTokens();
    if (!accessToken || !deviceCode) return null;
    const wsBase = API_CONFIG.baseUrl.replace(/^http/i, 'ws');
    return `${wsBase}/ws/webrtc/${encodeURIComponent(deviceCode)}?token=${encodeURIComponent(accessToken)}`;
  },

  getCameraStreamUrl: (deviceCode: string): string | null => {
    const { accessToken } = getStoredTokens();
    if (!accessToken || !deviceCode) return null;
    return `${API_CONFIG.baseUrl}/hardware/camera/stream/${encodeURIComponent(deviceCode)}?token=${encodeURIComponent(accessToken)}`;
  },

  listPosIntegrations: () =>
    apiFetch<BackendPosIntegration[]>('/pos/integrations'),

  connectPos: (payload: {
    location_id: number;
    terminal_label: string;
    provider_name: string;
    credentials?: Record<string, string>;
    webhook_secret?: string;
  }) =>
    apiFetch<BackendPosIntegration>('/pos/connect', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  syncPos: (integrationId: number) =>
    apiFetch<{ integration_id: number; status: string; is_demo: boolean; last_synced_at: string }>(
      `/pos/sync/${integrationId}`,
      { method: 'POST' }
    ),

  listTransactions: () => apiFetch<BackendPosTransaction[]>('/pos/transactions?limit=100'),

  listTeam: () => apiFetch<BackendTeamMember[]>('/team'),

  addTeamMember: (payload: {
    full_name: string;
    email: string;
    role: string;
    allowed_location_ids?: number[] | null;
    reference_photos?: Record<string, string>;
  }) =>
    apiFetch<BackendTeamMember>('/team', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getBilling: () =>
    apiFetch<{
      subscription: {
        plan_name: string;
        status: string;
        max_locations: number;
        max_cameras: number;
        monthly_price_inr: number;
      };
      usage: {
        registered_locations: number;
        registered_cameras: number;
        connected_cameras: number;
      };
      invoices: Array<{
        id: string;
        date: string;
        period: string;
        amount: number;
        status: string;
        plan: string;
      }>;
    }>('/billing'),

  getDashboardSummary: (locationId: string, range: DateRangeKey) => {
    const params = new URLSearchParams({ range });
    if (locationId !== 'all' && /^\d+$/.test(locationId)) {
      params.set('location_id', locationId);
    }
    return apiFetch<BackendAnalyticsSummary>(`/dashboard/summary?${params.toString()}`);
  },

  getRecognitionSummary: (locationId: string) => {
    const params = new URLSearchParams();
    if (locationId !== 'all' && /^\d+$/.test(locationId)) {
      params.set('location_id', locationId);
    }
    const qs = params.toString();
    return apiFetch<BackendRecognitionSummary>(
      `/recognition/summary${qs ? `?${qs}` : ''}`
    );
  },

  listVisitors: () =>
    apiFetch<
      Array<{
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
        photo_deleted_at?: string | null;
        first_seen_at: string;
        last_seen_at: string;
      }>
    >('/recognition/visitors'),

  listVisitorPhotos: (visitorCode: string) =>
    apiFetch<{
      visitor_code: string;
      visit_count: number;
      total_photo_records: number;
      photos: Array<{
        id: number;
        visit_id: number | null;
        status: string;
        captured_at: string;
        expires_at: string;
        deleted_at: string | null;
        quality_score: number;
        liveness_score: number;
        liveness_passed: boolean;
        detector_model: string;
      }>;
    }>(`/recognition/visitors/${encodeURIComponent(visitorCode)}/photos`),

  fetchVisitorPhotoUrl: async (visitorCode: string, photoId?: number): Promise<string> => {
    const { accessToken } = getStoredTokens();
    const path = photoId
      ? `/recognition/visitors/${encodeURIComponent(visitorCode)}/photos/${photoId}`
      : `/recognition/visitors/${encodeURIComponent(visitorCode)}/photo`;
    const res = await fetch(`${API_CONFIG.baseUrl}${path}`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    });
    if (!res.ok) {
      const msg = res.status === 410 ? 'Visitor photo expired (7-day retention).' : 'Visitor photo unavailable.';
      throw new ApiError(msg, res.status);
    }
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },

  rematchVisitorImage: (image_b64: string, threshold?: number) =>
    apiFetch<{
      matched: boolean;
      decision?: string;
      reason?: string;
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
    }>('/recognition/visitors/rematch', {
      method: 'POST',
      body: JSON.stringify(threshold !== undefined ? { image_b64, threshold } : { image_b64 }),
    }),

  listMatchEvents: (verification_status?: string) =>
    apiFetch<
      Array<{
        id: number;
        location_id: number | null;
        track_id: string | null;
        decision: string;
        verification_status: string;
        matched_visitor_code: string | null;
        candidate_visitor_code: string | null;
        confidence_score: number;
        second_best_score: number;
        threshold_used: number;
        liveness_score: number;
        quality_score: number;
        has_probe_photo: boolean;
        reason: string | null;
        reviewed_at: string | null;
        review_notes: string | null;
        created_at: string;
      }>
    >(`/recognition/match-events${verification_status ? `?verification_status=${encodeURIComponent(verification_status)}` : ''}`),

  fetchMatchProbePhotoUrl: async (matchEventId: number): Promise<string> => {
    const { accessToken } = getStoredTokens();
    const res = await fetch(`${API_CONFIG.baseUrl}/recognition/match-events/${matchEventId}/probe-photo`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    });
    if (!res.ok) {
      throw new ApiError('Probe photo unavailable.', res.status);
    }
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },

  resolveMatchEvent: (
    matchEventId: number,
    payload: { action: 'confirm_existing' | 'create_new' | 'reject'; visitor_code?: string; notes?: string }
  ) =>
    apiFetch<{ match_event_id: number; verification_status: string; visitor_code: string | null }>(
      `/recognition/match-events/${matchEventId}/resolve`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),

  mergeVisitors: (payload: { source_visitor_code: string; target_visitor_code: string; reason: string }) =>
    apiFetch<{
      merged: boolean;
      source_visitor_code: string;
      target_visitor_code: string;
      target_visit_count: number;
      moved_visits: number;
      moved_photos: number;
    }>('/recognition/visitors/merge', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listStaffProfiles: () =>
    apiFetch<
      Array<{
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
      }>
    >('/staff'),

  enrollStaff: (payload: {
    display_name: string;
    role_title: string;
    consent_granted: boolean;
    angle_images: Record<string, string>;
  }) =>
    apiFetch<{ id: number; staff_code: string; display_name: string }>('/staff/enroll', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  reclassifyDetection: (
    eventId: number,
    payload: { new_classification: 'staff' | 'visitor'; staff_code?: string; reason?: string }
  ) =>
    apiFetch<{ event_id: number; classification: string; corrected: boolean }>(
      `/recognition/events/${eventId}/reclassify`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),

  withdrawConsent: (subject_code: string, reason = 'Consent withdrawn via dashboard') =>
    apiFetch<{ subject_code: string; consent_status: string; deleted_embeddings: number }>(
      '/recognition/consent/withdraw',
      {
        method: 'POST',
        body: JSON.stringify({ subject_code, reason }),
      }
    ),

  purgeExpiredEmbeddings: () =>
    apiFetch<{ purged_expired_embeddings: number; deleted_expired_photos?: number }>(
      '/recognition/retention/purge',
      { method: 'POST' }
    ),

  getRetentionPolicy: () =>
    apiFetch<BackendRetentionPolicy>('/privacy/retention-policy'),

  updateRetentionPolicy: (payload: {
    embedding_retention_mode: 'mode_a' | 'mode_b';
    biometric_policy_authorized: boolean;
    accept_privacy_notice: boolean;
    privacy_notice_version?: string;
  }) =>
    apiFetch<BackendRetentionPolicy>('/privacy/retention-policy', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  runRetentionCleanup: () =>
    apiFetch<{
      cleanup: {
        checked_at: string;
        deleted_photos: number;
        deleted_embeddings: number;
        failed_deletions: number;
      };
      policy: BackendRetentionPolicy | null;
    }>('/privacy/retention/cleanup', { method: 'POST' }),

  deleteVisitorData: (visitorCode: string, reason = 'Deletion requested from dashboard') =>
    apiFetch<{
      visitor_code: string;
      deleted_photo: boolean;
      deleted_embeddings: number;
      consent_status: string;
    }>(`/privacy/visitors/${encodeURIComponent(visitorCode)}?reason=${encodeURIComponent(reason)}`, {
      method: 'DELETE',
    }),

  deleteAccountRetentionData: () =>
    apiFetch<{
      account_id: number;
      deleted_photos: number;
      deleted_embeddings: number;
      deleted_at: string;
    }>('/privacy/account-data', { method: 'DELETE' }),

  simulateRecognition: (
    scenario: 'new_visitor' | 'returning_visitor' | 'staff_entry' | 'low_confidence' | 'anonymous_opt_out',
    locationId?: string
  ) =>
    apiFetch<Record<string, unknown>>('/recognition/simulate', {
      method: 'POST',
      body: JSON.stringify({
        scenario,
        location_id: locationId && /^\d+$/.test(locationId) ? Number(locationId) : null,
      }),
    }),

  // --- Hospitality Fault Detection & Reconciliation ---
  getHospitalitySummary: (locationId?: string) => {
    const params = new URLSearchParams();
    if (locationId && locationId !== 'all' && /^\d+$/.test(locationId)) {
      params.set('location_id', locationId);
    }
    const qs = params.toString();
    return apiFetch<BackendHospitalitySummary>(`/hospitality/summary${qs ? `?${qs}` : ''}`);
  },

  listFaultAlerts: (filters?: { locationId?: string; caseType?: string; status?: string }) => {
    const params = new URLSearchParams();
    if (filters?.locationId && filters.locationId !== 'all' && /^\d+$/.test(filters.locationId)) {
      params.set('location_id', filters.locationId);
    }
    if (filters?.caseType && filters.caseType !== 'all') {
      params.set('case_type', filters.caseType);
    }
    if (filters?.status && filters.status !== 'all') {
      params.set('status', filters.status);
    }
    const qs = params.toString();
    return apiFetch<BackendFaultAlert[]>(`/hospitality/alerts${qs ? `?${qs}` : ''}`);
  },

  updateFaultAlert: (alertId: number, status: 'open' | 'acknowledged' | 'resolved' | 'dismissed', resolutionNote?: string) =>
    apiFetch<BackendFaultAlert>(`/hospitality/alerts/${alertId}`, {
      method: 'PATCH',
      body: JSON.stringify({ status, resolution_note: resolutionNote }),
    }),

  reconcileHospitality: (locationId?: string) => {
    const params = new URLSearchParams();
    if (locationId && locationId !== 'all' && /^\d+$/.test(locationId)) {
      params.set('location_id', locationId);
    }
    const qs = params.toString();
    return apiFetch<BackendFaultAlert[]>(`/hospitality/reconcile${qs ? `?${qs}` : ''}`, {
      method: 'POST',
    });
  },

  listRooms: (locationId?: string) => {
    const params = new URLSearchParams();
    if (locationId && locationId !== 'all' && /^\d+$/.test(locationId)) {
      params.set('location_id', locationId);
    }
    const qs = params.toString();
    return apiFetch<BackendRoom[]>(`/hospitality/rooms${qs ? `?${qs}` : ''}`);
  },

  createRoom: (payload: {
    location_id: number;
    room_number: string;
    room_tier: string;
    expected_nightly_rate: number;
    corridor_camera_id?: number | null;
    reception_camera_id?: number | null;
  }) =>
    apiFetch<BackendRoom>('/hospitality/rooms', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listZoneRules: (locationId?: string) => {
    const params = new URLSearchParams();
    if (locationId && locationId !== 'all' && /^\d+$/.test(locationId)) {
      params.set('location_id', locationId);
    }
    const qs = params.toString();
    return apiFetch<BackendCameraZoneRule[]>(`/hospitality/zone-rules${qs ? `?${qs}` : ''}`);
  },

  createZoneRule: (payload: {
    location_id: number;
    camera_id: number;
    zone_name: string;
    zone_type: 'reception' | 'corridor_room' | 'restricted_staff_only' | 'general';
    mapped_room_id?: number | null;
    restricted_start_hour?: number | null;
    restricted_end_hour?: number | null;
    alert_on_non_staff?: boolean;
  }) =>
    apiFetch<BackendCameraZoneRule>('/hospitality/zone-rules', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listBookings: (locationId?: string) => {
    const params = new URLSearchParams();
    if (locationId && locationId !== 'all' && /^\d+$/.test(locationId)) {
      params.set('location_id', locationId);
    }
    const qs = params.toString();
    return apiFetch<BackendBooking[]>(`/hospitality/bookings${qs ? `?${qs}` : ''}`);
  },

  createBooking: (payload: {
    location_id: number;
    room_id: number;
    booking_ref?: string;
    guest_label: string;
    booked_tier: string;
    logged_nightly_rate: number;
    logged_total_amount?: number;
    payment_mode: string;
    check_in_at: string;
    check_out_at: string;
    logged_days?: number;
    notes?: string;
  }) =>
    apiFetch<BackendBooking>('/hospitality/bookings', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  ingestRoomActivity: (payload: {
    location_id: number;
    camera_id?: number | null;
    room_id?: number | null;
    activity_type:
      | 'reception_checkin'
      | 'key_handover'
      | 'room_entry'
      | 'room_exit'
      | 'reception_checkout'
      | 'restricted_intrusion';
    person_classification?: 'visitor' | 'staff' | 'unknown';
    track_id?: string;
  }) =>
    apiFetch<{ event_id: number; activity_type: string; clip_id: number | null; alerts_generated: BackendFaultAlert[] }>(
      '/hospitality/activity',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),

  simulateHospitalityCase: (
    caseType: 'stay_duration_mismatch' | 'price_tier_mismatch' | 'unregistered_guest' | 'restricted_intrusion',
    locationId?: string
  ) =>
    apiFetch<BackendFaultAlert>('/hospitality/simulate-case', {
      method: 'POST',
      body: JSON.stringify({
        case_type: caseType,
        location_id: locationId && locationId !== 'all' && /^\d+$/.test(locationId) ? Number(locationId) : null,
      }),
    }),

  getClipMediaUrl: (apiRelativeUrl: string): string => {
    const { accessToken } = getStoredTokens();
    const origin = API_CONFIG.baseUrl.replace(/\/api\/v1\/?$/, '');
    const sep = apiRelativeUrl.includes('?') ? '&' : '?';
    return accessToken
      ? `${origin}${apiRelativeUrl}${sep}token=${encodeURIComponent(accessToken)}`
      : `${origin}${apiRelativeUrl}`;
  },
};

export interface BackendEvidenceClip {
  id: number;
  clip_code: string;
  camera_id?: number | null;
  camera_label: string;
  duration_sec: number;
  fps: number;
  width: number;
  height: number;
  captured_at: string;
  stream_url: string;
  thumbnail_url: string;
  video_url: string;
}

export interface BackendFaultAlert {
  id: number;
  alert_code: string;
  location_id: number;
  location_name: string;
  room_id?: number | null;
  room_number?: string | null;
  room_tier?: string | null;
  booking_id?: number | null;
  booking_ref?: string | null;
  case_type: 'stay_duration_mismatch' | 'price_tier_mismatch' | 'unregistered_guest' | 'restricted_intrusion';
  severity: 'critical' | 'high' | 'medium';
  status: 'open' | 'acknowledged' | 'resolved' | 'dismissed';
  title: string;
  summary: string;
  observed_days?: number | null;
  logged_days?: number | null;
  expected_amount?: number | null;
  logged_amount?: number | null;
  unaccounted_amount?: number | null;
  timeline?: Record<string, any> | null;
  primary_camera_id?: number | null;
  primary_camera_code?: string | null;
  primary_camera_name?: string | null;
  clips: BackendEvidenceClip[];
  detected_at: string;
  resolved_at?: string | null;
  resolution_note?: string | null;
  is_demo: boolean;
}

export interface BackendHospitalitySummary {
  open_alerts: number;
  critical_alerts: number;
  stay_duration_count: number;
  price_tier_count: number;
  unregistered_guest_count: number;
  restricted_intrusion_count: number;
  total_unaccounted_amount: number;
  total_rooms: number;
  active_bookings: number;
  evidence_clips_count: number;
}

export interface BackendRoom {
  id: number;
  location_id: number;
  location_name: string;
  room_number: string;
  room_tier: string;
  expected_nightly_rate: number;
  corridor_camera_id?: number | null;
  corridor_camera_name?: string | null;
  reception_camera_id?: number | null;
  reception_camera_name?: string | null;
  is_active: boolean;
  is_demo: boolean;
}

export interface BackendCameraZoneRule {
  id: number;
  location_id: number;
  camera_id: number;
  camera_name: string;
  device_code: string;
  zone_name: string;
  zone_type: 'reception' | 'corridor_room' | 'restricted_staff_only' | 'general';
  mapped_room_id?: number | null;
  mapped_room_number?: string | null;
  restricted_start_hour?: number | null;
  restricted_end_hour?: number | null;
  alert_on_non_staff: boolean;
  is_active: boolean;
  is_demo: boolean;
}

export interface BackendBooking {
  id: number;
  location_id: number;
  location_name: string;
  room_id: number;
  room_number: string;
  room_tier: string;
  expected_nightly_rate: number;
  booking_ref: string;
  guest_label: string;
  booked_tier: string;
  logged_nightly_rate: number;
  logged_total_amount: number;
  payment_mode: string;
  check_in_at: string;
  check_out_at: string;
  logged_days: number;
  status: string;
  notes?: string | null;
  is_demo: boolean;
}

export interface BackendRecognitionSummary {
  visitor_dashboard: {
    unique_visitors: number;
    first_time_visitors: number;
    returning_visitors: number;
    total_visits: number;
    repeat_visitor_percentage: number;
    repeat_visit_frequency: number;
    total_entry_events: number;
    total_exit_events: number;
    visit_history: Array<{
      id: number;
      visitor_code: string;
      visit_type: string;
      entered_at: string;
      exited_at: string | null;
      is_demo: boolean;
    }>;
  };
  staff_dashboard: {
    total_registered_staff: number;
    staff_entry_events: number;
    staff_exit_events: number;
    staff_visitor_contribution: number;
    attendance_history: Array<{
      id: number;
      staff_code: string;
      display_name: string;
      event_type: string;
      confidence_score: number;
      occurred_at: string;
    }>;
  };
  recognition_dashboard: {
    successful_matches: number;
    unmatched_detections: number;
    low_confidence_matches: number;
    recognition_errors: number;
    recent_logs: Array<{
      id: number;
      track_id: string;
      outcome: string;
      confidence_score: number;
      threshold_used: number;
      reason: string | null;
      created_at: string;
    }>;
  };
  recent_detections: Array<{
    id: number;
    track_id: string;
    direction: string;
    classification: string;
    confidence_score: number;
    processing_mode: string;
    occurred_at: string;
  }>;
  privacy_policy: {
    anonymous_mode_supported: boolean;
    embeddings_encrypted: boolean;
    default_visitor_retention_days: number;
    pseudonymous_visitor_ids: boolean;
  };
}

export interface BackendRetentionPolicy {
  photo_retention_days: number;
  embedding_retention_mode: 'mode_a' | 'mode_b';
  biometric_policy_authorized: boolean;
  privacy_notice_version: string;
  privacy_notice_accepted_at: string | null;
  active_photos_count: number;
  photos_awaiting_deletion: number;
  failed_photo_deletions: number;
  expired_photos_deleted: number;
  expired_embeddings_deleted: number;
  active_visitor_embeddings: number;
  last_successful_cleanup_at: string | null;
  cleanup_service_status: string;
  scheduler_running: boolean;
  next_scheduled_cleanup_at: string | null;
  backup_compliance_note: string;
}

export interface AnalyticsSnapshot {
  totalVisitors: number;
  visitorDelta: string;
  totalSales: number;
  salesDelta: string;
  posTransactions: number;
  txDelta: string;
  avgTransactionValue: number;
  atvDelta: string;
  pos1Sales: number;
  pos2Sales: number;
  entriesCount: number;
  exitsCount: number;
  peakWindow: string;
  salesPerVisitor: number;
  series: Array<HourlyMetric | DailyTrendMetric>;
}
