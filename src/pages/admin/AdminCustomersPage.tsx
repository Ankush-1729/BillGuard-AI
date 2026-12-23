import { useCallback, useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import {
  AdminErrorBanner,
  AdminLoadingBlock,
  AdminPageHeader,
  AdminStatusBadge,
  formatDateTime,
  formatInr,
} from '../../components/admin/AdminUI';
import { adminApi } from '../../services/adminApi';

export function AdminCustomersPage() {
  const [items, setItems] = useState<any[]>([]);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminApi.getCustomers({
        approval_status: statusFilter || undefined,
        search: search || undefined,
      });
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load customer accounts.');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div>
      <AdminPageHeader
        title="Platform Customers"
        subtitle="Directory of tenant organizations, account owners, locations, cameras, and recurring plan revenue."
        hasDemo={items.some((i) => i.is_demo)}
        onRefresh={load}
        refreshing={loading}
      />
      <AdminErrorBanner message={error} />

      <div className="bg-white rounded-2xl border border-slate-200 p-4 mb-5 flex flex-col sm:flex-row gap-3 items-stretch sm:items-center justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search company name, slug, or owner email..."
            className="w-full rounded-lg border border-slate-200 pl-9 pr-3 py-2 text-sm focus:border-[#1A6B8E] focus:outline-none"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-700 bg-white focus:border-[#1A6B8E] focus:outline-none"
        >
          <option value="">All Approval States</option>
          <option value="approved">Approved</option>
          <option value="pending">Pending</option>
          <option value="suspended">Suspended</option>
          <option value="rejected">Rejected</option>
        </select>
      </div>

      {loading && items.length === 0 ? (
        <AdminLoadingBlock />
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <th className="py-3 px-4">Customer Workspace</th>
                <th className="py-3 px-4">Account Owner</th>
                <th className="py-3 px-4">Approval</th>
                <th className="py-3 px-4">Subscription</th>
                <th className="py-3 px-4">Footprint</th>
                <th className="py-3 px-4">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {items.map((c) => (
                <tr key={c.id} className="hover:bg-slate-50/70">
                  <td className="py-3.5 px-4">
                    <div className="flex items-center gap-2 font-semibold text-[#0B3B60]">
                      <span>{c.name}</span>
                    </div>
                    <div className="text-xs text-slate-500">/{c.slug}</div>
                  </td>
                  <td className="py-3.5 px-4">
                    <div className="font-medium text-slate-800">{c.owner_name}</div>
                    <div className="text-xs text-slate-500">{c.owner_email}</div>
                  </td>
                  <td className="py-3.5 px-4">
                    <AdminStatusBadge value={c.approval_status} />
                  </td>
                  <td className="py-3.5 px-4">
                    <div className="font-medium text-slate-800">{c.plan_name}</div>
                    <div className="text-xs text-slate-500">
                      {formatInr(c.monthly_price_inr)}/mo • {c.subscription_status}
                    </div>
                  </td>
                  <td className="py-3.5 px-4 text-xs text-slate-600">
                    {c.locations_count} locations • {c.cameras_count} cameras • {c.buses_count ?? 0}/{c.max_buses ?? 150} buses
                  </td>
                  <td className="py-3.5 px-4 text-xs text-slate-500">{formatDateTime(c.created_at)}</td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-10 text-center text-sm text-slate-500">
                    No customer accounts match your filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
