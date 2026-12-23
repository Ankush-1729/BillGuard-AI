import { API_CONFIG } from './apiClient';

const ADMIN_ACCESS_KEY = 'billguard_admin_access_token';
const ADMIN_REFRESH_KEY = 'billguard_admin_refresh_token';
const ADMIN_USER_KEY = 'billguard_admin_user';

export interface AdminProfile {
  id: number;
  email: string;
  full_name: string;
  portal: 'super_admin' | 'admin_tech';
  is_super_admin: boolean;
  assigned_project_ids: number[] | null;
}

export function getAdminAccessToken(): string | null {
  return localStorage.getItem(ADMIN_ACCESS_KEY);
}

export function getStoredAdminProfile(): AdminProfile | null {
  const raw = localStorage.getItem(ADMIN_USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AdminProfile;
  } catch {
    return null;
  }
}

export function storeAdminSession(accessToken: string, refreshToken: string, admin: AdminProfile) {
  localStorage.setItem(ADMIN_ACCESS_KEY, accessToken);
  localStorage.setItem(ADMIN_REFRESH_KEY, refreshToken);
  localStorage.setItem(ADMIN_USER_KEY, JSON.stringify(admin));
}

export function clearAdminSession() {
  localStorage.removeItem(ADMIN_ACCESS_KEY);
  localStorage.removeItem(ADMIN_REFRESH_KEY);
  localStorage.removeItem(ADMIN_USER_KEY);
}

async function tryRefreshAdminToken(): Promise<string | null> {
  const refresh = localStorage.getItem(ADMIN_REFRESH_KEY);
  if (!refresh) return null;
  try {
    const res = await fetch(`${API_CONFIG.baseUrl}/admin/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (!res.ok) {
      clearAdminSession();
      return null;
    }
    const data = await res.json();
    storeAdminSession(data.access_token, data.refresh_token, data.admin);
    return data.access_token;
  } catch {
    return null;
  }
}

export async function adminFetch<T>(
  path: string,
  options: RequestInit = {},
  retryOnAuth = true
): Promise<T> {
  const token = getAdminAccessToken();
  const res = await fetch(`${API_CONFIG.baseUrl}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
  });

  if (res.status === 401 && retryOnAuth) {
    const nextToken = await tryRefreshAdminToken();
    if (nextToken) {
      return adminFetch<T>(path, options, false);
    }
  }

  if (!res.ok) {
    const text = await res.text();
    let detail = `Admin API error (${res.status})`;
    try {
      const parsed = JSON.parse(text);
      if (parsed?.detail) detail = typeof parsed.detail === 'string' ? parsed.detail : JSON.stringify(parsed.detail);
    } catch {
      if (text) detail = text;
    }
    throw new Error(detail);
  }

  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const adminApi = {
  login: async (email: string, password: string, mode: 'super_admin' | 'admin_tech' = 'super_admin') => {
    const endpoint = mode === 'admin_tech' ? '/admin/auth/tech-login' : '/admin/auth/login';
    const data = await adminFetch<{
      access_token: string;
      refresh_token: string;
      admin: AdminProfile;
    }>(endpoint, { method: 'POST', body: JSON.stringify({ email, password }) }, false);
    storeAdminSession(data.access_token, data.refresh_token, data.admin);
    return data.admin;
  },

  demoLogin: async () => {
    const data = await adminFetch<{
      access_token: string;
      refresh_token: string;
      admin: AdminProfile;
    }>('/admin/auth/demo-login', { method: 'POST' }, false);
    storeAdminSession(data.access_token, data.refresh_token, data.admin);
    return data.admin;
  },

  me: () => adminFetch<AdminProfile>('/admin/auth/me'),

  logout: async () => {
    try {
      if (getAdminAccessToken()) {
        await adminFetch('/admin/auth/logout', { method: 'POST' }, false);
      }
    } finally {
      clearAdminSession();
    }
  },

  getDashboardSummary: () => adminFetch<any>('/admin/dashboard/summary'),
  getCustomers: (params?: { approval_status?: string; search?: string }) => {
    const q = new URLSearchParams();
    if (params?.approval_status) q.set('approval_status', params.approval_status);
    if (params?.search) q.set('search', params.search);
    const qs = q.toString();
    return adminFetch<{ items: any[]; total: number }>(`/admin/customers${qs ? `?${qs}` : ''}`);
  },
  getApprovals: () => adminFetch<{ items: any[]; total: number }>('/admin/approvals'),
  updateApproval: (accountId: number, payload: { approval_status: string; notes?: string }) =>
    adminFetch<any>(`/admin/approvals/${accountId}`, { method: 'PATCH', body: JSON.stringify(payload) }),

  getOrders: (orderStatus?: string) =>
    adminFetch<{ items: any[] }>(`/admin/orders${orderStatus ? `?order_status=${encodeURIComponent(orderStatus)}` : ''}`),
  createOrder: (payload: {
    account_id: number;
    order_type: string;
    description: string;
    amount_inr: number;
    payment_status: string;
    order_status: string;
  }) => adminFetch<any>('/admin/orders', { method: 'POST', body: JSON.stringify(payload) }),
  updateOrder: (orderId: number, payload: { order_status?: string; payment_status?: string; description?: string }) =>
    adminFetch<any>(`/admin/orders/${orderId}`, { method: 'PATCH', body: JSON.stringify(payload) }),

  getRevenue: () => adminFetch<{ summary: any; invoices: any[]; payments: any[] }>('/admin/revenue'),
  recordPayment: (payload: { account_id: number; invoice_id?: number; amount_inr: number; provider: string; status: string }) =>
    adminFetch<any>('/admin/revenue/payments', { method: 'POST', body: JSON.stringify(payload) }),

  getExpenses: () => adminFetch<{ total_expenses_inr: number; items: any[] }>('/admin/expenses'),
  createExpense: (payload: {
    category: string;
    vendor: string;
    description: string;
    amount_inr: number;
    incurred_date: string;
    status: string;
  }) => adminFetch<any>('/admin/expenses', { method: 'POST', body: JSON.stringify(payload) }),

  getTeams: () => adminFetch<{ teams: any[] }>('/admin/teams'),
  createTeam: (payload: { name: string; specialty: string; lead_name: string }) =>
    adminFetch<any>('/admin/teams', { method: 'POST', body: JSON.stringify(payload) }),
  addTeamMember: (payload: {
    team_id: number;
    full_name: string;
    email: string;
    role_title: string;
    assigned_project_ids: number[];
    password?: string;
  }) => adminFetch<any>('/admin/teams/members', { method: 'POST', body: JSON.stringify(payload) }),
  assignMemberProjects: (memberId: number, assigned_project_ids: number[]) =>
    adminFetch<any>(`/admin/teams/members/${memberId}/projects`, {
      method: 'PATCH',
      body: JSON.stringify({ assigned_project_ids }),
    }),

  getProjects: () => adminFetch<{ scoped_portal: string; items: any[] }>('/admin/projects'),
  createProject: (payload: {
    account_id: number;
    assigned_team_id?: number | null;
    title: string;
    scope_summary: string;
    status: string;
    target_date?: string;
  }) => adminFetch<any>('/admin/projects', { method: 'POST', body: JSON.stringify(payload) }),
  updateProject: (projectId: number, payload: { assigned_team_id?: number; status?: string; scope_summary?: string }) =>
    adminFetch<any>(`/admin/projects/${projectId}`, { method: 'PATCH', body: JSON.stringify(payload) }),

  getSubscriptions: () => adminFetch<{ items: any[] }>('/admin/subscriptions'),
  updateSubscription: (subId: number, payload: Record<string, any>) =>
    adminFetch<any>(`/admin/subscriptions/${subId}`, { method: 'PATCH', body: JSON.stringify(payload) }),

  getSupportTickets: () => adminFetch<{ items: any[] }>('/admin/support'),
  createSupportTicket: (payload: { account_id: number; assigned_team_id?: number | null; subject: string; priority: string }) =>
    adminFetch<any>('/admin/support', { method: 'POST', body: JSON.stringify(payload) }),
  updateSupportTicket: (ticketId: number, payload: { assigned_team_id?: number; priority?: string; status?: string }) =>
    adminFetch<any>(`/admin/support/${ticketId}`, { method: 'PATCH', body: JSON.stringify(payload) }),

  getSettings: () => adminFetch<{ items: any[] }>('/admin/settings'),
  updateSetting: (key: string, payload: { value_json: Record<string, any>; description?: string }) =>
    adminFetch<any>(`/admin/settings/${encodeURIComponent(key)}`, { method: 'PUT', body: JSON.stringify(payload) }),

  getAuditLogs: (actionPrefix?: string) =>
    adminFetch<{ items: any[] }>(
      `/admin/audit-logs${actionPrefix ? `?action_prefix=${encodeURIComponent(actionPrefix)}` : ''}`
    ),
};
