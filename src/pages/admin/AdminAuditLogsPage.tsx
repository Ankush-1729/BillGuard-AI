import { useCallback, useEffect, useState } from 'react';
import {
  AdminErrorBanner,
  AdminLoadingBlock,
  AdminPageHeader,
  formatDateTime,
} from '../../components/admin/AdminUI';
import { adminApi } from '../../services/adminApi';

export function AdminAuditLogsPage() {
  const [logs, setLogs] = useState<any[]>([]);
  const [prefix, setPrefix] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminApi.getAuditLogs(prefix || undefined);
      setLogs(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load audit logs.');
    } finally {
      setLoading(false);
    }
  }, [prefix]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div>
      <AdminPageHeader
        title="Security & Financial Audit Logs"
        subtitle="Immutable record of Super Admin approvals, order modifications, payment settlements, and login attempts."
        onRefresh={load}
        refreshing={loading}
      />
      <AdminErrorBanner message={error} />

      <div className="mb-4 flex justify-end">
        <select
          value={prefix}
          onChange={(e) => setPrefix(e.target.value)}
          className="rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white text-slate-700"
        >
          <option value="">All Platform Events</option>
          <option value="admin.customer_">Customer Approvals</option>
          <option value="admin.order_">Order Changes</option>
          <option value="admin.payment_">Payment Settlements</option>
          <option value="admin.expense_">Expenses</option>
          <option value="admin.login">Admin Logins</option>
        </select>
      </div>

      {loading && logs.length === 0 ? (
        <AdminLoadingBlock />
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                <th className="py-3 px-4">Timestamp</th>
                <th className="py-3 px-4">Action</th>
                <th className="py-3 px-4">Actor</th>
                <th className="py-3 px-4">Target</th>
                <th className="py-3 px-4">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {logs.map((log) => (
                <tr key={log.id} className="hover:bg-slate-50/70">
                  <td className="py-3 px-4 text-slate-500 whitespace-nowrap">{formatDateTime(log.created_at)}</td>
                  <td className="py-3 px-4 font-mono font-semibold text-[#0B3B60]">{log.action}</td>
                  <td className="py-3 px-4 text-slate-700">{log.actor_email}</td>
                  <td className="py-3 px-4 text-slate-600">
                    {log.customer_name} • {log.resource_type} {log.resource_id ? `(${log.resource_id})` : ''}
                  </td>
                  <td className="py-3 px-4 font-mono text-[11px] text-slate-500 max-w-xs truncate">
                    {log.details ? JSON.stringify(log.details) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
