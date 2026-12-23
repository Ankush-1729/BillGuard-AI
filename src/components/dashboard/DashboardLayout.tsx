import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate, Link } from 'react-router-dom';
import {
  LayoutDashboard,
  ShieldAlert,
  Video,
  PlugZap,
  GitCompareArrows,
  ScanFace,
  FileBarChart2,
  Cpu,
  MapPin,
  Users,
  CreditCard,
  Settings,
  LogOut,
  Bus,
  Bell,
  ChevronDown,
  Menu,
  X,
  Calendar,
  ExternalLink,
  CheckCheck,
} from 'lucide-react';
import { BrandLogo } from '../common/BrandLogo';
import { useAppContext } from '../../context/AppContext';
import { getStoredTokens } from '../../services/apiClient';
import { DateRangeKey } from '../../types';

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/dashboard/fault-alerts', label: 'Fault Alerts AI', icon: ShieldAlert },
  { to: '/dashboard/monitoring', label: 'Live Monitoring', icon: Video },
  { to: '/dashboard/integrations', label: 'POS Integrations', icon: PlugZap },
  { to: '/dashboard/analytics', label: 'Combined Analytics', icon: GitCompareArrows },
  { to: '/dashboard/recognition', label: 'Visitor & Staff AI', icon: ScanFace },
  { to: '/dashboard/fleet', label: 'Fleet & Bus AI', icon: Bus },
  { to: '/dashboard/reports', label: 'Reports', icon: FileBarChart2 },
  { to: '/dashboard/devices', label: 'Device Management', icon: Cpu },
  { to: '/dashboard/locations', label: 'Locations', icon: MapPin },
  { to: '/dashboard/team', label: 'Team Management', icon: Users },
  { to: '/dashboard/billing', label: 'Billing', icon: CreditCard },
  { to: '/dashboard/settings', label: 'Settings', icon: Settings },
];

const ROUTE_TITLES: Record<string, string> = {
  '/dashboard': 'Executive Overview',
  '/dashboard/fault-alerts': 'Fault Alerts & Hotel Audit AI',
  '/dashboard/monitoring': 'Live Monitoring',
  '/dashboard/integrations': 'POS Integrations',
  '/dashboard/analytics': 'Combined Business Analytics',
  '/dashboard/recognition': 'Visitor & Staff Recognition AI',
  '/dashboard/fleet': 'Fleet Management & Bus Intelligence',
  '/dashboard/reports': 'Reports & Exports',
  '/dashboard/devices': 'Device Management',
  '/dashboard/locations': 'Business Locations',
  '/dashboard/team': 'Team Management',
  '/dashboard/billing': 'Billing & Subscription',
  '/dashboard/settings': 'Workspace Settings',
};

export function DashboardLayout() {
  const {
    user,
    logout,
    locations,
    selectedLocationId,
    setSelectedLocationId,
    dateRange,
    setDateRange,
    notifications,
    markAllNotificationsRead,
    openFaultAlertsCount,
    backendMode,
    wsStatus,
  } = useAppContext();

  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    if (!getStoredTokens().accessToken) {
      navigate('/', { replace: true });
      return;
    }
    if (
      (user.approvalStatus && user.approvalStatus !== 'approved') ||
      (user.subscriptionStatus && user.subscriptionStatus !== 'active')
    ) {
      logout();
      navigate('/', { replace: true });
    }
  }, [navigate, user.approvalStatus, user.subscriptionStatus, logout]);

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  const pageTitle = ROUTE_TITLES[location.pathname] || 'Dashboard';
  const unreadCount = notifications.filter((n) => n.unread).length;

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const sidebarContent = (
    <div className="flex flex-col h-full bg-white text-slate-700">
      <div className="h-16 px-5 flex items-center justify-between border-b border-slate-200 shrink-0">
        <Link to="/" className="focus:outline-none">
          <BrandLogo variant="light" size="sm" showTagline />
        </Link>
        <button
          type="button"
          onClick={() => setMobileMenuOpen(false)}
          className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-[#0B3B60] hover:bg-slate-100"
          aria-label="Close sidebar"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <div className="px-4 pt-4 pb-2">
        <div className="rounded-lg bg-[#F8FAFC] border border-slate-200 px-3 py-2 flex items-center justify-between">
          <span className="text-[11px] font-medium text-slate-600">Workspace Mode</span>
          <span
            className={`text-[10px] font-semibold px-2 py-0.5 rounded border ${
              backendMode === 'api'
                ? wsStatus === 'connected'
                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  : 'bg-blue-50 text-[#1A6B8E] border-blue-200'
                : 'bg-amber-50 text-amber-800 border-amber-200'
            }`}
          >
            {backendMode === 'api'
              ? wsStatus === 'connected'
                ? 'Live WS'
                : 'API Connected'
              : 'Offline'}
          </span>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-2 space-y-0.5" aria-label="Dashboard navigation">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            onClick={() => setMobileMenuOpen(false)}
              className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-[#0B3B60] text-white'
                  : 'text-slate-600 hover:text-[#0B3B60] hover:bg-slate-100'
              }`
            }
          >
            <item.icon className="w-4 h-4 shrink-0" />
            <span className="truncate flex-1">{item.label}</span>
            {item.to === '/dashboard/fault-alerts' && openFaultAlertsCount > 0 && (
              <span className="px-1.5 py-0.5 rounded-full bg-rose-600 text-white text-[10px] font-bold">
                {openFaultAlertsCount}
              </span>
            )}
          </NavLink>
        ))}
      </nav>

      {/* Bottom User Profile & Logout */}
      <div className="p-3 border-t border-slate-200 bg-[#F8FAFC] shrink-0">
        <div className="flex items-center gap-3 px-2 py-1.5 rounded-lg">
          <div className="w-8 h-8 rounded-full bg-[#0B3B60] text-white flex items-center justify-center text-xs font-semibold shrink-0">
            {user.name
              .split(' ')
              .map((n) => n[0])
              .join('')
              .slice(0, 2)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-xs font-semibold text-[#0B3B60] truncate">{user.name}</p>
            <p className="text-[11px] text-slate-500 truncate">{user.role}</p>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            title="Logout"
            className="p-1.5 rounded-lg text-slate-400 hover:text-[#0B3B60] hover:bg-slate-200/70 transition-colors"
            aria-label="Logout"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-[#111827] flex">
      {/* Desktop Fixed Sidebar */}
      <aside className="hidden lg:block print:hidden w-64 fixed inset-y-0 left-0 z-30 border-r border-slate-200 bg-white">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden print:hidden flex">
          <div
            className="fixed inset-0 bg-slate-900/40 backdrop-blur-[1px]"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div className="relative z-10 w-72 max-w-[85vw] h-full shadow-xl border-r border-slate-200">
            {sidebarContent}
          </div>
        </div>
      )}

      {/* Main Content Wrapper */}
      <div className="flex-1 lg:pl-64 print:pl-0 flex flex-col min-w-0">
        {/* Top Navigation Bar */}
        <header className="print:hidden sticky top-0 z-20 h-16 bg-white/95 backdrop-blur-md border-b border-slate-200 px-4 sm:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <div className="flex items-center gap-2.5">
                <h1 className="text-base sm:text-lg font-semibold text-[#0B3B60] truncate">
                  {pageTitle}
                </h1>
                <span
                  className={`hidden sm:inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                    backendMode === 'api'
                      ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                      : 'bg-amber-50 border-amber-200 text-amber-800'
                  }`}
                >
                  {backendMode === 'api' ? 'FastAPI Connected' : 'API Offline'}
                </span>
              </div>
            </div>
          </div>

          {/* Right Controls: Location Selector, Date Range, Notifications, Profile */}
          <div className="flex items-center gap-2 sm:gap-2.5 shrink-0">
            {/* Location Selector */}
            <div className="hidden md:flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5">
              <MapPin className="w-3.5 h-3.5 text-slate-500 shrink-0" />
              <select
                value={selectedLocationId}
                onChange={(e) => setSelectedLocationId(e.target.value)}
                aria-label="Select business location"
                className="bg-transparent text-xs font-medium text-[#0B3B60] outline-none cursor-pointer pr-1"
              >
                <option value="all">All Locations ({locations.length})</option>
                {locations.map((loc) => (
                  <option key={loc.id} value={loc.id}>
                    {loc.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Date Range Selector */}
            <div className="hidden sm:flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5">
              <Calendar className="w-3.5 h-3.5 text-slate-500 shrink-0" />
              <select
                value={dateRange}
                onChange={(e) => setDateRange(e.target.value as DateRangeKey)}
                aria-label="Select date range"
                className="bg-transparent text-xs font-medium text-[#0B3B60] outline-none cursor-pointer"
              >
                <option value="today">Today</option>
                <option value="7d">Last 7 Days</option>
                <option value="30d">Last 30 Days</option>
              </select>
            </div>

            {/* Notification Bell */}
            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setNotifOpen((o) => !o);
                  setProfileOpen(false);
                }}
                className="relative p-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 transition-colors"
                aria-label="Notifications"
              >
                <Bell className="w-4 h-4" />
                {unreadCount > 0 && (
                  <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-[#1A6B8E] text-white text-[10px] font-bold flex items-center justify-center">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-xl bg-white border border-slate-200 shadow-lg z-40 overflow-hidden">
                  <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
                    <span className="text-xs font-semibold text-[#0B3B60]">Notifications</span>
                    <button
                      type="button"
                      onClick={markAllNotificationsRead}
                      className="inline-flex items-center gap-1 text-[11px] font-medium text-[#1A6B8E] hover:underline"
                    >
                      <CheckCheck className="w-3.5 h-3.5" /> Mark all read
                    </button>
                  </div>
                  <div className="divide-y divide-slate-100 max-h-72 overflow-y-auto">
                    {notifications.map((n) => (
                      <div
                        key={n.id}
                        className={`px-4 py-3 text-xs ${n.unread ? 'bg-slate-50' : 'bg-white'}`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[#0B3B60]">{n.title}</span>
                          <span className="text-[10px] text-slate-400 shrink-0">{n.time}</span>
                        </div>
                        <p className="text-slate-600 mt-1 leading-relaxed">{n.description}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* User Profile Dropdown */}
            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setProfileOpen((o) => !o);
                  setNotifOpen(false);
                }}
                className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 pl-2 pr-2.5 py-1.5 transition-colors"
              >
                <div className="w-6 h-6 rounded-full bg-[#0B3B60] text-white text-[10px] font-semibold flex items-center justify-center">
                  {user.name
                    .split(' ')
                    .map((n) => n[0])
                    .join('')
                    .slice(0, 2)}
                </div>
                <span className="hidden sm:inline text-xs font-medium text-[#0B3B60]">
                  {user.name}
                </span>
                <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
              </button>

              {profileOpen && (
                <div className="absolute right-0 mt-2 w-56 rounded-xl bg-white border border-slate-200 shadow-lg z-40 py-1.5">
                  <div className="px-4 py-2.5 border-b border-slate-100">
                    <p className="text-xs font-semibold text-[#0B3B60] truncate">{user.name}</p>
                    <p className="text-[11px] text-slate-500 truncate">{user.email}</p>
                  </div>
                  <Link
                    to="/dashboard/settings"
                    onClick={() => setProfileOpen(false)}
                    className="block px-4 py-2 text-xs text-slate-700 hover:bg-slate-50"
                  >
                    Workspace Settings
                  </Link>
                  <Link
                    to="/dashboard/billing"
                    onClick={() => setProfileOpen(false)}
                    className="block px-4 py-2 text-xs text-slate-700 hover:bg-slate-50"
                  >
                    Billing &amp; Plan
                  </Link>
                  <Link
                    to="/"
                    onClick={() => setProfileOpen(false)}
                    className="flex items-center justify-between px-4 py-2 text-xs text-slate-700 hover:bg-slate-50"
                  >
                    <span>Public Homepage</span>
                    <ExternalLink className="w-3 h-3 text-slate-400" />
                  </Link>
                  <div className="my-1 border-t border-slate-100" />
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="w-full text-left px-4 py-2 text-xs font-medium text-rose-600 hover:bg-rose-50"
                  >
                    Sign Out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Mobile Location & Date Filters Bar */}
        <div className="md:hidden print:hidden bg-white border-b border-slate-200 px-4 py-2.5 flex items-center gap-2 overflow-x-auto">
          <select
            value={selectedLocationId}
            onChange={(e) => setSelectedLocationId(e.target.value)}
            aria-label="Mobile location selector"
            className="text-xs font-medium bg-[#F8FAFC] border border-slate-200 rounded-lg px-2.5 py-1.5 text-[#0B3B60]"
          >
            <option value="all">All Locations ({locations.length})</option>
            {locations.map((loc) => (
              <option key={loc.id} value={loc.id}>
                {loc.name}
              </option>
            ))}
          </select>
          <select
            value={dateRange}
            onChange={(e) => setDateRange(e.target.value as DateRangeKey)}
            aria-label="Mobile date range selector"
            className="text-xs font-medium bg-[#F8FAFC] border border-slate-200 rounded-lg px-2.5 py-1.5 text-[#0B3B60]"
          >
            <option value="today">Today</option>
            <option value="7d">7 Days</option>
            <option value="30d">30 Days</option>
          </select>
        </div>

        {/* Page Content */}
        <main className="flex-1 p-4 sm:p-6 lg:p-7 max-w-[1440px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
