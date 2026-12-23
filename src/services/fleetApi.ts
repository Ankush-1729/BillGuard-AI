import { API_CONFIG, getStoredTokens } from './apiClient';

async function fleetFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const { accessToken } = getStoredTokens();
  const res = await fetch(`${API_CONFIG.baseUrl}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...(options.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    let detail = `Fleet API error (${res.status})`;
    try {
      const parsed = JSON.parse(text);
      if (parsed?.detail) detail = typeof parsed.detail === 'string' ? parsed.detail : JSON.stringify(parsed.detail);
    } catch {
      if (text) detail = text;
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const fleetApi = {
  getDashboard: (filters?: {
    bus_number?: string;
    route_id?: string;
    driver_id?: string;
    status?: string;
    date_str?: string;
  }) => {
    const q = new URLSearchParams();
    if (filters?.bus_number) q.set('bus_number', filters.bus_number);
    if (filters?.route_id) q.set('route_id', filters.route_id);
    if (filters?.driver_id) q.set('driver_id', filters.driver_id);
    if (filters?.status) q.set('status', filters.status);
    if (filters?.date_str) q.set('date_str', filters.date_str);
    const qs = q.toString();
    return fleetFetch<any>(`/fleet/dashboard${qs ? `?${qs}` : ''}`);
  },

  getBuses: (search?: string, limit = 200, offset = 0) => {
    const q = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (search) q.set('search', search);
    return fleetFetch<{ total: number; max_buses: number; items: any[] }>(`/fleet/buses?${q.toString()}`);
  },

  registerBus: (payload: any) =>
    fleetFetch<any>('/fleet/buses', { method: 'POST', body: JSON.stringify(payload) }),

  bulkRegisterBuses: (payload: {
    count: number;
    registration_prefix: string;
    start_number: number;
    bus_name_prefix: string;
    bus_type: string;
    seating_capacity: number;
    assigned_route_id?: number | null;
  }) => fleetFetch<any>('/fleet/buses/bulk', { method: 'POST', body: JSON.stringify(payload) }),

  updateBus: (busId: number, payload: any) =>
    fleetFetch<any>(`/fleet/buses/${busId}`, { method: 'PATCH', body: JSON.stringify(payload) }),

  deleteBus: (busId: number) =>
    fleetFetch<any>(`/fleet/buses/${busId}`, { method: 'DELETE' }),

  getDriversAndConductors: () => fleetFetch<any>('/fleet/drivers'),

  registerDriver: (payload: any) =>
    fleetFetch<any>('/fleet/drivers', { method: 'POST', body: JSON.stringify(payload) }),

  registerConductor: (payload: any) =>
    fleetFetch<any>('/fleet/conductors', { method: 'POST', body: JSON.stringify(payload) }),

  assignCrew: (payload: {
    bus_id: number;
    trip_id?: number | null;
    driver_id?: number | null;
    conductor_id?: number | null;
    notes?: string;
  }) => fleetFetch<any>('/fleet/assignments', { method: 'POST', body: JSON.stringify(payload) }),

  getLiveGps: () => fleetFetch<{ buses: any[]; routes: any[] }>('/fleet/gps/live'),

  getBusGpsHistory: (busId: number) => fleetFetch<{ bus_code: string; registration_number: string; events: any[] }>(`/fleet/gps/history/${busId}`),

  sendGpsPing: (payload: {
    bus_id: number;
    latitude: number;
    longitude: number;
    speed_kmph: number;
    movement_status: 'running' | 'stopped' | 'offline';
    source_type: 'gps_device' | 'mobile_app' | 'simulated_demo';
  }) => fleetFetch<any>('/fleet/gps/ping', { method: 'POST', body: JSON.stringify(payload) }),

  getRoutesAndTrips: () => fleetFetch<{ routes: any[]; trips: any[] }>('/fleet/routes'),

  createRoute: (payload: any) =>
    fleetFetch<any>('/fleet/routes', { method: 'POST', body: JSON.stringify(payload) }),

  createTrip: (payload: any) =>
    fleetFetch<any>('/fleet/trips', { method: 'POST', body: JSON.stringify(payload) }),

  updateTripStatus: (tripId: number, status: string) =>
    fleetFetch<any>(`/fleet/trips/${tripId}`, { method: 'PATCH', body: JSON.stringify({ status }) }),

  getIntelligence: () => fleetFetch<any>('/fleet/intelligence'),

  recordPassengerEvent: (payload: any) =>
    fleetFetch<any>('/fleet/intelligence/events', { method: 'POST', body: JSON.stringify(payload) }),

  getTicketing: () => fleetFetch<any>('/fleet/ticketing'),

  connectBusPos: (payload: { bus_id: number; provider_name: string; sync_mode: string }) =>
    fleetFetch<any>('/fleet/ticketing/connect', { method: 'POST', body: JSON.stringify(payload) }),

  recordTicketTx: (payload: any) =>
    fleetFetch<any>('/fleet/ticketing/transactions', { method: 'POST', body: JSON.stringify(payload) }),

  getFleetTeam: () => fleetFetch<{ items: any[] }>('/fleet/team'),

  createFleetTeamMember: (payload: any) =>
    fleetFetch<any>('/fleet/team', { method: 'POST', body: JSON.stringify(payload) }),
};
