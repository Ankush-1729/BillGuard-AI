import React, { useCallback, useEffect, useState } from 'react';
import { SlidersHorizontal } from 'lucide-react';
import { Modal } from '../../components/common/Modal';
import {
  AdminErrorBanner,
  AdminLoadingBlock,
  AdminPageHeader,
  AdminStatusBadge,
  formatInr,
} from '../../components/admin/AdminUI';
import { adminApi } from '../../services/adminApi';

export function AdminSubscriptionsPage() {
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<any | null>(null);
  const [planName, setPlanName] = useState('');
  const [status, setStatus] = useState('active');
  const [monthlyPrice, setMonthlyPrice] = useState('');
  const [maxLocations, setMaxLocations] = useState('');
  const [maxCameras, setMaxCameras] = useState('');
  const [maxBuses, setMaxBuses] = useState('150');

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminApi.getSubscriptions();
      setItems(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load subscriptions.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const openEdit = (sub: any) => {
    setEditing(sub);
    setPlanName(sub.plan_name);
    setStatus(sub.status);
    setMonthlyPrice(String(sub.monthly_price_inr));
    setMaxLocations(String(sub.max_locations));
    setMaxCameras(String(sub.max_cameras));
    setMaxBuses(String(sub.max_buses ?? 150));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await adminApi.updateSubscription(editing.id, {
        plan_name: planName,
        status,
        monthly_price_inr: Number(monthlyPrice),
        max_locations: Number(maxLocations),
        max_cameras: Number(maxCameras),
        max_buses: Number(maxBuses),
      });
      setEditing(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update subscription.');
    }
  };

  return (
    <div>
      <AdminPageHeader
        title="Customer Subscriptions & Quotas"
        subtitle="Control plan tiers, MRR pricing, location entitlements, and camera limits."
        hasDemo={items.some((s) => s.is_demo)}
        onRefresh={load}
        refreshing={loading}
      />
      <AdminErrorBanner message={error} />

      {loading && items.length === 0 ? (
        <AdminLoadingBlock />
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                <th className="py-3 px-4">Customer</th>
                <th className="py-3 px-4">Plan Tier</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Monthly Price</th>
                <th className="py-3 px-4">Quotas</th>
                <th className="py-3 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {items.map((s) => (
                <tr key={s.id}>
                  <td className="py-3.5 px-4 font-semibold text-[#0B3B60]">
                    <span className="mr-2">{s.customer_name}</span>
                  </td>
                  <td className="py-3.5 px-4 text-slate-700">{s.plan_name}</td>
                  <td className="py-3.5 px-4"><AdminStatusBadge value={s.status} /></td>
                  <td className="py-3.5 px-4 font-semibold text-[#0B3B60]">{formatInr(s.monthly_price_inr)}/mo</td>
                  <td className="py-3.5 px-4 text-xs text-slate-600">
                    {s.max_locations} locations • {s.max_cameras} cameras • {s.max_buses ?? 150} buses
                  </td>
                  <td className="py-3.5 px-4 text-right">
                    <button
                      type="button"
                      onClick={() => openEdit(s)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-[#0B3B60] hover:bg-slate-50"
                    >
                      <SlidersHorizontal className="w-3.5 h-3.5" />
                      Modify
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={Boolean(editing)} onClose={() => setEditing(null)} title={`Edit Subscription — ${editing?.customer_name || ''}`}>
        <form onSubmit={handleSave} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Plan Name</label>
            <input type="text" required value={planName} onChange={(e) => setPlanName(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Status</label>
              <select value={status} onChange={(e) => setStatus(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
                <option value="trialing">Trialing</option>
                <option value="active">Active</option>
                <option value="past_due">Past Due</option>
                <option value="cancelled">Cancelled</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Monthly Price (INR)</label>
              <input type="number" required min="0" value={monthlyPrice} onChange={(e) => setMonthlyPrice(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Max Locations</label>
              <input type="number" required min="1" value={maxLocations} onChange={(e) => setMaxLocations(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Max Cameras</label>
              <input type="number" required min="1" value={maxCameras} onChange={(e) => setMaxCameras(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Max Buses</label>
              <input type="number" required min="1" value={maxBuses} onChange={(e) => setMaxBuses(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setEditing(null)} className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600">Cancel</button>
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Save Changes</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
