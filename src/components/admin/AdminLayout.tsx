import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate, useOutletContext } from 'react-router-dom';
import {
  Activity,
  BadgeCheck,
  Building2,
  ClipboardList,
  CreditCard,
  FolderKanban,
  HeadphonesIcon,
  IndianRupee,
  LayoutDashboard,
  LogOut,
  Menu,
  Receipt,
  Settings,
  ShieldAlert,
  ShieldCheck,
  UsersRound,
  X,
} from 'lucide-react';
import { BrandLogo } from '../common/BrandLogo';
import { adminApi, AdminProfile, clearAdminSession, getAdminAccessToken } from '../../services/adminApi';

interface AdminContextValue {
  admin: AdminProfile;
}

export function useAdminContext() {
  return useOutletContext<AdminContextValue>();
}

const SUPER_ADMIN_NAV = [
  { to: '/admin/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/admin/customers', label: 'Customers', icon: Building2 },
  { to: '/admin/approvals', label: 'Approvals', icon: BadgeCheck },
  { to: '/admin/orders', label: 'Orders', icon: ClipboardList },
  { to: '/admin/revenue', label: 'Revenue', icon: IndianRupee },
  { to: '/admin/expenses', label: 'Expenses', icon: Receipt },
  { to: '/admin/teams', label: 'Technical Teams', icon: UsersRound },
  { to: '/admin/projects', label: 'Projects', icon: FolderKanban },
  { to: '/admin/subscriptions', label: 'Subscriptions', icon: CreditCard },
  { to: '/admin/support', label: 'Support', icon: HeadphonesIcon },
  { to: '/admin/settings', label: 'Settings', icon: Settings },
  { to: '/admin/audit-logs', label: 'Audit Logs', icon: ShieldAlert },
];

const TECH_NAV = [{ to: '/admin/projects', label: 'Assigned Projects', icon: FolderKanban }];

export function AdminLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const [admin, setAdmin] = useState<AdminProfile | null>(null);
  const [checking, setChecking] = useState(true);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    let active = true;
    const token = getAdminAccessToken();
    if (!token) {
      navigate('/admin/login', { replace: true });
      return;
    }

    adminApi
      .me()
      .then((profile) => {
        if (!active) return;
        setAdmin(profile);
        setChecking(false);
        if (profile.portal === 'admin_tech' && location.pathname !== '/admin/projects') {
          navigate('/admin/projects', { replace: true });
        }
      })
      .catch(() => {
        if (!active) return;
        clearAdminSession();
        navigate('/admin/login', { replace: true });
      });

    return () => {
      active = false;
    };
  }, [navigate, location.pathname]);

  const handleLogout = async () => {
    await adminApi.logout();
    navigate('/admin/login', { replace: true });
  };

  if (checking || !admin) {
    return (
      <div className="min-h-screen bg-[#F8FAFC] flex items-center justify-center">
        <div className="text-center">
          <Activity className="w-8 h-8 text-[#1A6B8E] animate-spin mx-auto mb-3" />
          <p className="text-sm font-medium text-slate-600">Verifying platform admin session...</p>
        </div>
      </div>
    );
  }

  const navItems = admin.portal === 'admin_tech' ? TECH_NAV : SUPER_ADMIN_NAV;

  const sidebarContent = (
    <div className="flex flex-col h-full bg-[#0B3B60] text-white">
      <div className="px-5 py-5 border-b border-white/10">
        <BrandLogo variant="dark" size="sm" />
        <div className="mt-3 inline-flex items-center gap-1.5 rounded-md bg-white/10 border border-white/15 px-2.5 py-1 text-[11px] font-semibold tracking-wide text-emerald-200">
          <ShieldCheck className="w-3.5 h-3.5" />
          {admin.portal === 'admin_tech' ? 'TECHNICAL TEAM PORTAL' : 'SUPER ADMIN PORTAL'}
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-[#1A6B8E] text-white shadow-sm'
                    : 'text-slate-200 hover:bg-white/10 hover:text-white'
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      <div className="p-4 border-t border-white/10 bg-[#082C48]">
        <div className="text-xs font-semibold text-white truncate">{admin.full_name}</div>
        <div className="text-[11px] text-slate-300 truncate">{admin.email}</div>
        <div className="mt-3 flex items-center gap-2">
          <button
            type="button"
            onClick={handleLogout}
            className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-white/10 hover:bg-rose-500/80 px-3 py-2 text-xs font-semibold text-white transition-colors"
          >
            <LogOut className="w-3.5 h-3.5" />
            Sign Out
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#F8FAFC] flex">
      {/* Desktop Fixed Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 fixed inset-y-0 left-0 z-30">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 h-full">{sidebarContent}</aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 lg:pl-64 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 bg-white border-b border-slate-200 px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen((v) => !v)}
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
              aria-label="Toggle admin menu"
            >
              {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>
            <div>
              <span className="text-xs font-semibold uppercase tracking-wider text-[#1A6B8E]">
                BillGuard AI Platform Governance
              </span>
              <div className="text-xs text-slate-500 hidden sm:block">
                Isolated Super Admin Control Plane • Central SQLite DB
              </div>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <span className="hidden sm:inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-200 px-3 py-1 text-xs font-medium text-emerald-700">
              <ShieldCheck className="w-3.5 h-3.5" />
              {admin.portal === 'super_admin' ? 'Platform Owner' : 'Scoped Tech Engineer'}
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          <Outlet context={{ admin }} />
        </main>
      </div>
    </div>
  );
}
