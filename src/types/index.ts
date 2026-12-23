export type DateRangeKey = 'today' | '7d' | '30d';

export type DeviceKind = 'camera' | 'pos';

export type HardwareConnectionMethod =
  | 'raspberry_pi_agent'
  | 'ip_cctv_stream'
  | 'laptop_webcam_agent'
  | 'pos_webhook';

export type ConnectionStatus =
  | 'Demo / Not Connected'
  | 'Sandbox Configured (Demo)'
  | 'Online'
  | 'Offline'
  | 'Error'
  | 'Pending';

export interface BusinessLocation {
  id: string;
  name: string;
  industry: 'Retail' | 'Hotel' | 'Restaurant' | 'Shopping Mall' | 'Hostel' | 'Commercial Building' | 'Bus';
  city: string;
  address: string;
  pincode?: string | null;
  camerasCount: number;
  posTerminalsCount: number;
  visitorsToday: number;
  salesToday: number;
  transactionsToday: number;
  occupancyCurrent: number;
  occupancyCapacity: number;
}

export interface ManagedDevice {
  id: string;
  name: string;
  kind: DeviceKind;
  deviceType: string;
  connectionMethod?: HardwareConnectionMethod;
  ipAddress?: string | null;
  networkAccessMode?: 'direct' | 'vpn_tunnel' | 'edge_gateway' | null;
  cameraIndex?: number | null;
  isPrivateIp?: boolean;
  hasStreamConfigured?: boolean;
  maskedStreamEndpoint?: string | null;
  cameraStatus?: string;
  aiProcessingStatus?: string;
  aiFps?: number | null;
  providerOrModel: string;
  locationId: string;
  locationName: string;
  zone: string;
  status: ConnectionStatus;
  healthLabel: string;
  lastActive: string;
  ipOrEndpoint: string;
  notes: string;
}

export interface HourlyMetric {
  hour: string;
  visitors: number;
  entries: number;
  exits: number;
  pos1Sales: number;
  pos2Sales: number;
  totalSales: number;
  transactions: number;
}

export interface DailyTrendMetric {
  label: string;
  visitors: number;
  entries: number;
  exits: number;
  pos1Sales: number;
  pos2Sales: number;
  totalSales: number;
  transactions: number;
}

export interface PosTransaction {
  id: string;
  posSource: 'POS 1' | 'POS 2';
  providerName: string;
  locationId: string;
  timestamp: string;
  sortTimestamp: number;
  amount: number;
  paymentMethod: 'UPI' | 'Card' | 'Cash';
  status: 'Completed' | 'Pending' | 'Refunded';
}

export interface TeamMemberPhotos {
  front: string;
  left: string;
  right: string;
}

export interface TeamMember {
  id: string;
  name: string;
  email: string;
  role: 'Owner' | 'Operations Manager' | 'Store Analyst' | 'IT Integrator';
  locationAccess: string;
  status: 'Active' | 'Invited';
  lastSeen: string;
  photos?: TeamMemberPhotos;
}

export interface BillingInvoice {
  id: string;
  date: string;
  period: string;
  amount: number;
  status: 'Paid' | 'Demo Invoice';
  plan: string;
}

export interface NotificationItem {
  id: string;
  title: string;
  description: string;
  time: string;
  type: 'info' | 'warning' | 'success';
  unread: boolean;
}
