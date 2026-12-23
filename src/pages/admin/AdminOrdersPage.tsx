import React, { useCallback, useEffect, useState } from 'react';
import { Plus } from 'lucide-react';
import { Modal } from '../../components/common/Modal';
import {
  AdminErrorBanner,
  AdminLoadingBlock,
  AdminPageHeader,
  AdminStatusBadge,
  formatInr,
} from '../../components/admin/AdminUI';
import { adminApi } from '../../services/adminApi';

export function AdminOrdersPage() {
  const [orders, setOrders] = useState<any[]>([]);
  const [customers, setCustomers] = useState<any[]>([]);
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const [accountId, setAccountId] = useState('');
  const [orderType, setOrderType] = useState('hardware_kit');
  const [description, setDescription] = useState('');
  const [amountInr, setAmountInr] = useState('25000');
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ordRes, custRes] = await Promise.all([
        adminApi.getOrders(statusFilter || undefined),
        adminApi.getCustomers(),
      ]);
      setOrders(ordRes.items);
      setCustomers(custRes.items);
      if (!accountId && custRes.items.length > 0) {
        setAccountId(String(custRes.items[0].id));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load orders.');
    } finally {
      setLoading(false);
    }
  }, [statusFilter, accountId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await adminApi.createOrder({
        account_id: Number(accountId),
        order_type: orderType,
        description,
        amount_inr: Number(amountInr),
        payment_status: 'pending',
        order_status: 'approved',
      });
      setModalOpen(false);
      setDescription('');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create order.');
    } finally {
      setSaving(false);
    }
  };

  const handleOrderPatch = async (orderId: number, patch: { order_status?: string; payment_status?: string }) => {
    try {
      await adminApi.updateOrder(orderId, patch);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update order.');
    }
  };

  return (
    <div>
      <AdminPageHeader
        title="Hardware & Onboarding Orders"
        subtitle="Manage AI camera kit dispatches, bus gateway bundles, and fulfillment settlement."
        hasDemo={orders.some((o) => o.is_demo)}
        onRefresh={load}
        refreshing={loading}
        actions={
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B60] hover:bg-[#134E7A] text-white px-3.5 py-2 text-xs font-semibold transition-colors"
          >
            <Plus className="w-4 h-4" />
            New Order
          </button>
        }
      />
      <AdminErrorBanner message={error} />

      <div className="mb-4 flex justify-end">
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white text-slate-700"
        >
          <option value="">All Order Statuses</option>
          <option value="pending">Pending</option>
          <option value="approved">Approved</option>
          <option value="in_progress">In Progress</option>
          <option value="fulfilled">Fulfilled</option>
          <option value="cancelled">Cancelled</option>
        </select>
      </div>

      {loading && orders.length === 0 ? (
        <AdminLoadingBlock />
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <th className="py-3 px-4">Order</th>
                <th className="py-3 px-4">Customer</th>
                <th className="py-3 px-4">Amount</th>
                <th className="py-3 px-4">Payment</th>
                <th className="py-3 px-4">Fulfillment</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {orders.map((o) => (
                <tr key={o.id} className="hover:bg-slate-50/70">
                  <td className="py-3.5 px-4">
                    <div className="flex items-center gap-2 font-semibold text-[#0B3B60]">
                      <span>{o.order_code}</span>
                    </div>
                    <div className="text-xs text-slate-600">{o.description}</div>
                  </td>
                  <td className="py-3.5 px-4 text-xs font-medium text-slate-700">{o.customer_name}</td>
                  <td className="py-3.5 px-4 font-semibold text-[#0B3B60]">{formatInr(o.amount_inr)}</td>
                  <td className="py-3.5 px-4">
                    <select
                      value={o.payment_status}
                      onChange={(e) => handleOrderPatch(o.id, { payment_status: e.target.value })}
                      className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs bg-white text-slate-700"
                    >
                      <option value="pending">Pending</option>
                      <option value="paid">Paid</option>
                      <option value="overdue">Overdue</option>
                    </select>
                  </td>
                  <td className="py-3.5 px-4">
                    <div className="flex items-center gap-2">
                      <AdminStatusBadge value={o.order_status} />
                      <select
                        value={o.order_status}
                        onChange={(e) => handleOrderPatch(o.id, { order_status: e.target.value })}
                        className="rounded-lg border border-slate-200 px-2 py-1 text-xs bg-white text-slate-700"
                      >
                        <option value="pending">Pending</option>
                        <option value="approved">Approved</option>
                        <option value="in_progress">In Progress</option>
                        <option value="fulfilled">Fulfilled</option>
                        <option value="cancelled">Cancelled</option>
                      </select>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Create Customer Order">
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Customer Account</label>
            <select
              required
              value={accountId}
              onChange={(e) => setAccountId(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white"
            >
              {customers.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Order Type</label>
            <select
              value={orderType}
              onChange={(e) => setOrderType(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white"
            >
              <option value="hardware_kit">Hardware Kit</option>
              <option value="onboarding">Onboarding & Deployment</option>
              <option value="subscription">Enterprise Plan Top-Up</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Description</label>
            <input
              type="text"
              required
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="e.g. 2x Bus Cabin AI Counters + PoE Hub"
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Amount (INR)</label>
            <input
              type="number"
              required
              min="0"
              value={amountInr}
              onChange={(e) => setAmountInr(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setModalOpen(false)}
              className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold disabled:opacity-50"
            >
              {saving ? 'Creating...' : 'Create Order'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
