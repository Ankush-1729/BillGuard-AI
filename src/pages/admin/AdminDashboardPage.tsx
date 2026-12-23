import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  BadgeCheck,
  Building2,
  ClipboardList,
  CreditCard,
  IndianRupee,
  Receipt,
  TrendingUp,
  Wallet,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AdminErrorBanner,
  AdminLoadingBlock,
  AdminPageHeader,
  AdminStatusBadge,
  formatDateTime,
  formatInr,
} from '../../components/admin/AdminUI';
import { adminApi } from '../../services/adminApi';

export function AdminDashboardPage() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminApi.getDashboardSummary();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load dashboard metrics.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const kpis = data?.kpis;
  const chartData = kpis
    ? [
        { name: 'MRR', amount: kpis.monthly_recurring_revenue_inr },
        { name: 'Collected Revenue', amount: kpis.collected_revenue_inr },
        { name: 'Outstanding', amount: kpis.outstanding_payments_inr },
        { name: 'Expenses', amount: kpis.total_expenses_inr },
        { name: 'Net Profit', amount: kpis.net_profit_inr },
      ]
    : [];

  return (
    <div>
      <AdminPageHeader
        title="Super Admin Overview"
        subtitle="Real-time platform customers, onboarding approvals, orders, and unit economics from SQLite."
        hasDemo={data?.has_demo_data}
        onRefresh={load}
        refreshing={loading}
      />
      <AdminErrorBanner message={error} />

      {loading && !data ? (
        <AdminLoadingBlock />
      ) : kpis ? (
        <div className="space-y-6">
          {/* Row 1: Operational KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <KpiCard
              title="Total Customers"
              value={String(kpis.total_customers)}
              sub="Registered tenant workspaces"
              icon={Building2}
              tone="navy"
            />
            <KpiCard
              title="Pending Approvals"
              value={String(kpis.pending_approvals)}
              sub="Awaiting owner review"
              icon={BadgeCheck}
              tone={kpis.pending_approvals > 0 ? 'amber' : 'emerald'}
            />
            <KpiCard
              title="Active Subscriptions"
              value={String(kpis.active_subscriptions)}
              sub="Live recurring accounts"
              icon={CreditCard}
              tone="emerald"
            />
            <KpiCard
              title="Total Orders"
              value={String(kpis.total_orders)}
              sub={`${kpis.total_buses ?? 0} fleet buses (${kpis.running_buses ?? 0} running)`}
              icon={ClipboardList}
              tone="blue"
            />
            <KpiCard
              title="Pending Orders"
              value={String(kpis.pending_orders)}
              sub="Pending / in-progress fulfillment"
              icon={ClipboardList}
              tone="amber"
            />
          </div>

          {/* Row 2: Financial KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <KpiCard
              title="Monthly Recurring (MRR)"
              value={formatInr(kpis.monthly_recurring_revenue_inr)}
              sub="Active SaaS billing run-rate"
              icon={TrendingUp}
              tone="blue"
            />
            <KpiCard
              title="Collected Revenue"
              value={formatInr(kpis.collected_revenue_inr)}
              sub="Settled payments + paid orders"
              icon={IndianRupee}
              tone="emerald"
            />
            <KpiCard
              title="Outstanding Payments"
              value={formatInr(kpis.outstanding_payments_inr)}
              sub="Unpaid invoices + pending orders"
              icon={Wallet}
              tone="amber"
            />
            <KpiCard
              title="Total Expenses"
              value={formatInr(kpis.total_expenses_inr)}
              sub="Infra, hardware & logistics"
              icon={Receipt}
              tone="rose"
            />
            <KpiCard
              title="Net Profit"
              value={formatInr(kpis.net_profit_inr)}
              sub="Collected revenue minus expenses"
              icon={TrendingUp}
              tone={kpis.net_profit_inr >= 0 ? 'emerald' : 'rose'}
            />
          </div>

          {/* Chart & Pending Queue */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h2 className="text-base font-bold text-[#0B3B60]">Platform Financial Snapshot (INR)</h2>
                  <p className="text-xs text-slate-500">Aggregated directly from invoices, payments, orders, and expenses.</p>
                </div>
              </div>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#475569' }} />
                    <YAxis tick={{ fontSize: 12, fill: '#475569' }} />
                    <Tooltip formatter={(v: any) => formatInr(Number(v))} />
                    <Bar dataKey="amount" fill="#1A6B8E" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-col">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-base font-bold text-[#0B3B60]">Pending Customer Queue</h2>
                <Link to="/admin/approvals" className="text-xs font-semibold text-[#1A6B8E] hover:underline">
                  Manage all
                </Link>
              </div>
              {data.pending_accounts.length === 0 ? (
                <div className="flex-1 flex items-center justify-center text-xs text-slate-500 py-8">
                  All customer onboarding requests have been reviewed.
                </div>
              ) : (
                <div className="space-y-3">
                  {data.pending_accounts.map((acc: any) => (
                    <div key={acc.id} className="rounded-xl border border-amber-200 bg-amber-50/50 p-3.5">
                      <div className="flex items-start justify-between gap-2">
                        <div className="font-semibold text-sm text-[#0B3B60]">{acc.name}</div>
                      </div>
                      <p className="text-xs text-slate-600 mt-1">{acc.notes || 'Pending Super Admin approval'}</p>
                      <Link
                        to="/admin/approvals"
                        className="mt-2.5 inline-flex items-center text-xs font-semibold text-[#1A6B8E] hover:underline"
                      >
                        Review & Approve →
                      </Link>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Recent Orders & Recent Audit Logs */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-base font-bold text-[#0B3B60]">Recent Orders</h2>
                <Link to="/admin/orders" className="text-xs font-semibold text-[#1A6B8E] hover:underline">
                  View all orders
                </Link>
              </div>
              <div className="space-y-2.5">
                {data.recent_orders.map((o: any) => (
                  <div key={o.id} className="flex items-center justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/60 px-3.5 py-2.5">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-bold text-[#0B3B60]">{o.order_code}</span>
                      </div>
                      <div className="text-xs text-slate-600 truncate">{o.customer_name} • {o.description}</div>
                    </div>
                    <div className="text-right shrink-0">
                      <div className="text-xs font-bold text-slate-800">{formatInr(o.amount_inr)}</div>
                      <AdminStatusBadge value={o.order_status} />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-base font-bold text-[#0B3B60]">Recent Governance Audit Trail</h2>
                <Link to="/admin/audit-logs" className="text-xs font-semibold text-[#1A6B8E] hover:underline">
                  Full audit log
                </Link>
              </div>
              <div className="space-y-2.5">
                {data.recent_audit_logs.map((log: any) => (
                  <div key={log.id} className="flex items-center justify-between gap-3 rounded-xl border border-slate-100 px-3.5 py-2.5">
                    <div>
                      <div className="text-xs font-semibold text-[#0B3B60]">{log.action}</div>
                      <div className="text-[11px] text-slate-500">
                        {log.resource_type} {log.resource_id ? `• ${log.resource_id}` : ''}
                      </div>
                    </div>
                    <div className="text-[11px] text-slate-500 shrink-0">{formatDateTime(log.created_at)}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function KpiCard({
  title,
  value,
  sub,
  icon: Icon,
  tone,
}: {
  title: string;
  value: string;
  sub: string;
  icon: any;
  tone: 'navy' | 'blue' | 'emerald' | 'amber' | 'rose';
}) {
  const iconTone = {
    navy: 'bg-[#0B3B60]/10 text-[#0B3B60]',
    blue: 'bg-sky-50 text-[#1A6B8E]',
    emerald: 'bg-emerald-50 text-emerald-700',
    amber: 'bg-amber-50 text-amber-700',
    rose: 'bg-rose-50 text-rose-700',
  }[tone];

  return (
    <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-slate-500">{title}</span>
        <div className={`w-8 h-8 rounded-lg flex items-center justify-center ${iconTone}`}>
          <Icon className="w-4 h-4" />
        </div>
      </div>
      <div className="mt-2.5 text-xl font-bold text-[#0B3B60]">{value}</div>
      <div className="text-[11px] text-slate-500 mt-1">{sub}</div>
    </div>
  );
}
