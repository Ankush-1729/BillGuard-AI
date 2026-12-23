import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, PauseCircle, XCircle } from 'lucide-react';
import {
  AdminErrorBanner,
  AdminLoadingBlock,
  AdminPageHeader,
  AdminStatusBadge,
} from '../../components/admin/AdminUI';
import { adminApi } from '../../services/adminApi';

export function AdminApprovalsPage() {
  const [items, setItems] = useState<any[]>([]);
  const [notesMap, setNotesMap] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminApi.getApprovals();
      setItems(res.items);
      const map: Record<number, string> = {};
      res.items.forEach((c) => {
        map[c.id] = c.notes || '';
      });
      setNotesMap(map);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load approvals.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleDecision = async (accountId: number, status: 'approved' | 'rejected' | 'suspended' | 'pending') => {
    setBusyId(accountId);
    setError(null);
    try {
      await adminApi.updateApproval(accountId, {
        approval_status: status,
        notes: notesMap[accountId] || undefined,
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update customer approval.');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div>
      <AdminPageHeader
        title="Customer Approvals & Governance"
        subtitle="Approve onboarding workspaces, review KYB notes, or suspend customer access. Every decision writes an Audit Log."
        hasDemo={items.some((i) => i.is_demo)}
        onRefresh={load}
        refreshing={loading}
      />
      <AdminErrorBanner message={error} />

      {loading && items.length === 0 ? (
        <AdminLoadingBlock />
      ) : (
        <div className="space-y-4">
          {items.map((acc) => (
            <div
              key={acc.id}
              className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-4"
            >
              <div className="space-y-1.5 flex-1">
                <div className="flex flex-wrap items-center gap-2.5">
                  <h3 className="text-base font-bold text-[#0B3B60]">{acc.name}</h3>
                  <AdminStatusBadge value={acc.approval_status} />
                  {acc.subscription_status && (
                    <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                      Subscription: {acc.subscription_status}
                    </span>
                  )}
                </div>
                <div className="text-xs text-slate-600">
                  Owner: <strong>{acc.owner_name}</strong> ({acc.owner_email}) • Plan: {acc.plan_name}
                </div>
                <div className="pt-1 max-w-xl">
                  <input
                    type="text"
                    value={notesMap[acc.id] ?? ''}
                    onChange={(e) => setNotesMap((prev) => ({ ...prev, [acc.id]: e.target.value }))}
                    placeholder="Add onboarding or compliance verification notes..."
                    className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-xs text-slate-700 focus:border-[#1A6B8E] focus:outline-none"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2 shrink-0">
                <button
                  type="button"
                  disabled={busyId === acc.id}
                  onClick={() => handleDecision(acc.id, 'approved')}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white px-3 py-2 text-xs font-semibold transition-colors disabled:opacity-50"
                >
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  Approve
                </button>
                <button
                  type="button"
                  disabled={busyId === acc.id}
                  onClick={() => handleDecision(acc.id, 'suspended')}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-amber-200 bg-amber-50 hover:bg-amber-100 text-amber-800 px-3 py-2 text-xs font-semibold transition-colors disabled:opacity-50"
                >
                  <PauseCircle className="w-3.5 h-3.5" />
                  Suspend
                </button>
                <button
                  type="button"
                  disabled={busyId === acc.id}
                  onClick={() => handleDecision(acc.id, 'rejected')}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 px-3 py-2 text-xs font-semibold transition-colors disabled:opacity-50"
                >
                  <XCircle className="w-3.5 h-3.5" />
                  Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
