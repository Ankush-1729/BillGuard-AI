import React, { useCallback, useEffect, useState } from 'react';
import { Plus } from 'lucide-react';
import { Modal } from '../../components/common/Modal';
import {
  AdminErrorBanner,
  AdminLoadingBlock,
  AdminPageHeader,
  AdminStatusBadge,
  formatDateTime,
  formatInr,
} from '../../components/admin/AdminUI';
import { adminApi } from '../../services/adminApi';

export function AdminRevenuePage() {
  const [data, setData] = useState<{ summary: any; invoices: any[]; payments: any[] } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const [selectedInvoiceId, setSelectedInvoiceId] = useState('');
  const [amountInr, setAmountInr] = useState('');
  const [provider, setProvider] = useState('Razorpay Corporate UPI');
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminApi.getRevenue();
      setData(res);
      const unpaid = res.invoices.find((i) => i.status.toLowerCase() !== 'paid') || res.invoices[0];
      if (unpaid) {
        setSelectedInvoiceId(String(unpaid.id));
        setAmountInr(String(unpaid.amount_inr));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load revenue.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleRecordPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!data) return;
    const inv = data.invoices.find((i) => String(i.id) === selectedInvoiceId);
    if (!inv) return;
    setSaving(true);
    setError(null);
    try {
      await adminApi.recordPayment({
        account_id: inv.account_id,
        invoice_id: inv.id,
        amount_inr: Number(amountInr),
        provider,
        status: 'succeeded',
      });
      setModalOpen(false);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to record payment.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <AdminPageHeader
        title="Platform Revenue & Collections"
        subtitle="Track subscription invoices, hardware order collections, and settled customer payments."
        hasDemo={Boolean(data?.invoices?.some((i) => i.is_demo) || data?.payments?.some((p) => p.is_demo))}
        onRefresh={load}
        refreshing={loading}
        actions={
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B60] hover:bg-[#134E7A] text-white px-3.5 py-2 text-xs font-semibold"
          >
            <Plus className="w-4 h-4" />
            Record Payment
          </button>
        }
      />
      <AdminErrorBanner message={error} />

      {loading && !data ? (
        <AdminLoadingBlock />
      ) : data ? (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <SummaryBox title="Total Collected Revenue" value={formatInr(data.summary.collected_revenue_inr)} />
            <SummaryBox title="Subscription Payments" value={formatInr(data.summary.collected_payments_inr)} />
            <SummaryBox title="Paid Hardware Orders" value={formatInr(data.summary.collected_orders_inr)} />
            <SummaryBox title="Outstanding Receivables" value={formatInr(data.summary.outstanding_payments_inr)} />
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
            <div className="px-5 py-3.5 border-b border-slate-200 font-bold text-sm text-[#0B3B60]">
              Customer Invoices ({data.invoices.length})
            </div>
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                  <th className="py-3 px-4">Invoice</th>
                  <th className="py-3 px-4">Customer</th>
                  <th className="py-3 px-4">Period</th>
                  <th className="py-3 px-4">Amount</th>
                  <th className="py-3 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-sm">
                {data.invoices.map((inv) => (
                  <tr key={inv.id}>
                    <td className="py-3 px-4 font-semibold text-[#0B3B60]">
                      <span className="mr-2">{inv.invoice_number}</span>
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-700">{inv.customer_name}</td>
                    <td className="py-3 px-4 text-xs text-slate-500">{inv.period_label}</td>
                    <td className="py-3 px-4 font-semibold">{formatInr(inv.amount_inr)}</td>
                    <td className="py-3 px-4"><AdminStatusBadge value={inv.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
            <div className="px-5 py-3.5 border-b border-slate-200 font-bold text-sm text-[#0B3B60]">
              Settled Payment Ledger ({data.payments.length})
            </div>
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                  <th className="py-3 px-4">Reference</th>
                  <th className="py-3 px-4">Customer</th>
                  <th className="py-3 px-4">Method</th>
                  <th className="py-3 px-4">Amount</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Paid At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-sm">
                {data.payments.map((p) => (
                  <tr key={p.id}>
                    <td className="py-3 px-4 font-semibold text-[#0B3B60]">
                      <span className="mr-2">{p.payment_ref}</span>
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-700">{p.customer_name}</td>
                    <td className="py-3 px-4 text-xs text-slate-600">{p.method}</td>
                    <td className="py-3 px-4 font-semibold text-emerald-700">{formatInr(p.amount_inr)}</td>
                    <td className="py-3 px-4"><AdminStatusBadge value={p.status} /></td>
                    <td className="py-3 px-4 text-xs text-slate-500">{formatDateTime(p.paid_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Record Customer Payment">
        <form onSubmit={handleRecordPayment} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Invoice</label>
            <select
              value={selectedInvoiceId}
              onChange={(e) => {
                setSelectedInvoiceId(e.target.value);
                const found = data?.invoices.find((i) => String(i.id) === e.target.value);
                if (found) setAmountInr(String(found.amount_inr));
              }}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white"
            >
              {data?.invoices.map((inv) => (
                <option key={inv.id} value={inv.id}>
                  {inv.invoice_number} — {inv.customer_name} ({inv.status})
                </option>
              ))}
            </select>
          </div>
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
            <label className="block text-xs font-semibold text-slate-700 mb-1">Payment Method / Gateway</label>
            <input
              type="text"
              required
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600">
              Cancel
            </button>
            <button type="submit" disabled={saving} className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">
              {saving ? 'Recording...' : 'Confirm Settlement'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

function SummaryBox({ title, value }: { title: string; value: string }) {
  return (
    <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
      <div className="text-xs font-semibold text-slate-500">{title}</div>
      <div className="mt-2 text-xl font-bold text-[#0B3B60]">{value}</div>
    </div>
  );
}
