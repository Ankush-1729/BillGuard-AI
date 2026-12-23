import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppProvider } from './context/AppContext';
import { HomePage } from './pages/HomePage';
import { AuthPage } from './pages/AuthPage';
import { DashboardLayout } from './components/dashboard/DashboardLayout';
import { OverviewPage } from './pages/dashboard/OverviewPage';
import { FaultAlertsPage } from './pages/dashboard/FaultAlertsPage';
import { LiveMonitoringPage } from './pages/dashboard/LiveMonitoringPage';
import { PosIntegrationsPage } from './pages/dashboard/PosIntegrationsPage';
import { CombinedAnalyticsPage } from './pages/dashboard/CombinedAnalyticsPage';
import { ReportsPage } from './pages/dashboard/ReportsPage';
import { RecognitionPage } from './pages/dashboard/RecognitionPage';
import { FleetPage } from './pages/dashboard/FleetPage';
import { DeviceManagementPage } from './pages/dashboard/DeviceManagementPage';
import { LocationsPage } from './pages/dashboard/LocationsPage';
import { TeamPage } from './pages/dashboard/TeamPage';
import { BillingPage } from './pages/dashboard/BillingPage';
import { SettingsPage } from './pages/dashboard/SettingsPage';
import { AdminLayout } from './components/admin/AdminLayout';
import { AdminLoginPage } from './pages/admin/AdminLoginPage';
import { AdminDashboardPage } from './pages/admin/AdminDashboardPage';
import { AdminCustomersPage } from './pages/admin/AdminCustomersPage';
import { AdminApprovalsPage } from './pages/admin/AdminApprovalsPage';
import { AdminOrdersPage } from './pages/admin/AdminOrdersPage';
import { AdminRevenuePage } from './pages/admin/AdminRevenuePage';
import { AdminExpensesPage } from './pages/admin/AdminExpensesPage';
import { AdminTeamsPage } from './pages/admin/AdminTeamsPage';
import { AdminProjectsPage } from './pages/admin/AdminProjectsPage';
import { AdminSubscriptionsPage } from './pages/admin/AdminSubscriptionsPage';
import { AdminSupportPage } from './pages/admin/AdminSupportPage';
import { AdminSettingsPage } from './pages/admin/AdminSettingsPage';
import { AdminAuditLogsPage } from './pages/admin/AdminAuditLogsPage';

export function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Routes>
          {/* Public Marketing Homepage */}
          <Route path="/" element={<HomePage />} />

          {/* Authentication Routes */}
          <Route path="/login" element={<AuthPage mode="login" />} />
          <Route path="/get-started" element={<AuthPage mode="signup" />} />

          {/* Authenticated SaaS Customer Dashboard */}
          <Route path="/dashboard" element={<DashboardLayout />}>
            <Route index element={<OverviewPage />} />
            <Route path="fault-alerts" element={<FaultAlertsPage />} />
            <Route path="monitoring" element={<LiveMonitoringPage />} />
            <Route path="integrations" element={<PosIntegrationsPage />} />
            <Route path="analytics" element={<CombinedAnalyticsPage />} />
            <Route path="recognition" element={<RecognitionPage />} />
            <Route path="fleet" element={<FleetPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="devices" element={<DeviceManagementPage />} />
            <Route path="locations" element={<LocationsPage />} />
            <Route path="team" element={<TeamPage />} />
            <Route path="billing" element={<BillingPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>

          {/* Separate Super Admin & Technical Team Portal */}
          <Route path="/admin/login" element={<AdminLoginPage />} />
          <Route path="/admin" element={<AdminLayout />}>
            <Route index element={<Navigate to="/admin/dashboard" replace />} />
            <Route path="dashboard" element={<AdminDashboardPage />} />
            <Route path="customers" element={<AdminCustomersPage />} />
            <Route path="approvals" element={<AdminApprovalsPage />} />
            <Route path="orders" element={<AdminOrdersPage />} />
            <Route path="revenue" element={<AdminRevenuePage />} />
            <Route path="expenses" element={<AdminExpensesPage />} />
            <Route path="teams" element={<AdminTeamsPage />} />
            <Route path="projects" element={<AdminProjectsPage />} />
            <Route path="subscriptions" element={<AdminSubscriptionsPage />} />
            <Route path="support" element={<AdminSupportPage />} />
            <Route path="settings" element={<AdminSettingsPage />} />
            <Route path="audit-logs" element={<AdminAuditLogsPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AppProvider>
  );
}

export default App;
