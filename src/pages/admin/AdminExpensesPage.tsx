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

export function AdminExpensesPage() {
  const [items, setItems] = useState<any[]>([]);
  const [totalInr, setTotalInr] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const [category, setCategory] = useState('Cloud & GPU Inference');
  const [vendor, setVendor] = useState('');
  const [description, setDescription] = useState('');
  const [amountInr, setAmountInr] = useState('');
  const [incurredDate, setIncurredDate] = useState(new Date().toISOString().slice(0, 10));
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminApi.getExpenses();
      setItems(res.items);
      setTotalInr(res.total_expenses_inr);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load expenses.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await adminApi.createExpense({
        category,
        vendor,
        description,
        amount_inr: Number(amountInr),
        incurred_date: incurredDate,
        status: 'paid',
      });
      setModalOpen(false);
      setVendor('');
      setDescription('');
      setAmountInr('');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to log expense.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <AdminPageHeader
        title="Platform Operating Expenses"
        subtitle="Track cloud hosting, camera logistics, and field installation costs used to calculate Net Profit."
        hasDemo={items.some((e) => e.is_demo)}
        onRefresh={load}
        refreshing={loading}
        actions={
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B60] hover:bg-[#134E7A] text-white px-3.5 py-2 text-xs font-semibold"
          >
            <Plus className="w-4 h-4" />
            Log Expense
          </button>
        }
      />
      <AdminErrorBanner message={error} />

      <div className="bg-white rounded-2xl border border-slate-200 p-5 mb-5 flex items-center justify-between">
        <div>
          <div className="text-xs font-semibold text-slate-500">Total Recorded Operating Expenses</div>
          <div className="text-2xl font-bold text-[#0B3B60] mt-1">{formatInr(totalInr)}</div>
        </div>
        <div className="text-xs text-slate-500">{items.length} ledger entries</div>
      </div>

      {loading && items.length === 0 ? (
        <AdminLoadingBlock />
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                <th className="py-3 px-4">Code & Description</th>
                <th className="py-3 px-4">Category</th>
                <th className="py-3 px-4">Vendor</th>
                <th className="py-3 px-4">Date</th>
                <th className="py-3 px-4">Amount</th>
                <th className="py-3 px-4">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {items.map((exp) => (
                <tr key={exp.id}>
                  <td className="py-3.5 px-4">
                    <div className="flex items-center gap-2 font-semibold text-[#0B3B60]">
                      <span>{exp.expense_code}</span>
                    </div>
                    <div className="text-xs text-slate-600">{exp.description}</div>
                  </td>
                  <td className="py-3.5 px-4 text-xs text-slate-700">{exp.category}</td>
                  <td className="py-3.5 px-4 text-xs text-slate-600">{exp.vendor}</td>
                  <td className="py-3.5 px-4 text-xs text-slate-500">{exp.incurred_date}</td>
                  <td className="py-3.5 px-4 font-semibold text-rose-700">{formatInr(exp.amount_inr)}</td>
                  <td className="py-3.5 px-4"><AdminStatusBadge value={exp.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Record Operating Expense">
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Category</label>
            <input
              type="text"
              required
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Vendor</label>
            <input
              type="text"
              required
              value={vendor}
              onChange={(e) => setVendor(e.target.value)}
              placeholder="e.g. Cloud GPU Provider"
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Description</label>
            <input
              type="text"
              required
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Amount (INR)</label>
              <input
                type="number"
                required
                min="1"
                value={amountInr}
                onChange={(e) => setAmountInr(e.target.value)}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Date</label>
              <input
                type="date"
                required
                value={incurredDate}
                onChange={(e) => setIncurredDate(e.target.value)}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600">
              Cancel
            </button>
            <button type="submit" disabled={saving} className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">
              {saving ? 'Saving...' : 'Save Expense'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
