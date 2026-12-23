import { useState } from 'react';
import { CreditCard, MapPin, Camera, Download, CheckCircle2 } from 'lucide-react';
import { useAppContext } from '../../context/AppContext';
import { formatINR } from '../../utils/format';

export function BillingPage() {
  const { billingState } = useAppContext();
  const [downloadedId, setDownloadedId] = useState<string | null>(null);

  const handleDownloadInvoice = (id: string) => {
    setDownloadedId(id);
    setTimeout(() => setDownloadedId(null), 3000);
  };

  return (
    <div className="space-y-6">
      {/* Subscription Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 rounded-xl bg-[#0B3B60] text-white p-6 flex flex-col justify-between border border-slate-800">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <span className="inline-flex items-center rounded-md bg-white/10 border border-white/15 px-2.5 py-1 text-xs font-medium text-slate-200">
                Current Subscription
              </span>
              <h2 className="mt-3 text-2xl font-bold">{billingState.planName} Plan</h2>
              <p className="text-sm text-slate-300 mt-1">
                Up to {billingState.maxLocations} business locations, {billingState.maxCameras} AI cameras, and dynamic POS integrations.
              </p>
            </div>
            <div className="text-right">
              <p className="text-3xl font-bold tabular-nums">{formatINR(billingState.monthlyPriceInr)}</p>
              <p className="text-xs text-slate-400">per month</p>
            </div>
          </div>

          <div className="mt-6 pt-5 border-t border-white/10 flex flex-wrap items-center justify-between gap-3 text-xs text-slate-300">
            <span>Workspace Subscription Active</span>
            <span className="inline-flex items-center gap-1.5 text-emerald-400 font-medium">
              <CheckCircle2 className="w-4 h-4" /> Workspace Active
            </span>
          </div>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-[#0B3B60]">Usage Quota</h3>
            <span className="text-[11px] font-medium text-slate-600 bg-slate-100 rounded px-2 py-0.5">
              Live Usage
            </span>
          </div>

          <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-3.5 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <MapPin className="w-4 h-4 text-[#1A6B8E]" />
              <div>
                <p className="text-xs font-semibold text-[#0B3B60]">Registered Locations</p>
                <p className="text-[11px] text-slate-500">Limit: {billingState.maxLocations} locations</p>
              </div>
            </div>
            <span className="text-lg font-bold text-[#0B3B60] tabular-nums">
              {billingState.registeredLocations} / {billingState.maxLocations}
            </span>
          </div>

          <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-3.5 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Camera className="w-4 h-4 text-[#1A6B8E]" />
              <div>
                <p className="text-xs font-semibold text-[#0B3B60]">Connected Cameras</p>
                <p className="text-[11px] text-slate-500">
                  {billingState.connectedCameras} live connected • {billingState.registeredCameras} registered
                </p>
              </div>
            </div>
            <span className="text-lg font-bold text-[#0B3B60] tabular-nums">
              {billingState.connectedCameras} / {billingState.maxCameras}
            </span>
          </div>
        </div>
      </div>

      {/* Invoices Table */}
      <div className="rounded-2xl bg-white border border-slate-200 overflow-hidden shadow-2xs">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <CreditCard className="w-4 h-4 text-[#1A6B8E]" />
            <h3 className="text-sm font-bold text-[#0B3B60]">Subscription Invoices</h3>
          </div>
          {downloadedId && (
            <span className="text-xs font-medium text-emerald-700">
              Invoice {downloadedId} receipt preview ready.
            </span>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <th className="py-3 px-5">Invoice ID</th>
                <th className="py-3 px-5">Date</th>
                <th className="py-3 px-5">Plan &amp; Period</th>
                <th className="py-3 px-5">Amount</th>
                <th className="py-3 px-5">Status</th>
                <th className="py-3 px-5 text-right">Receipt</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {billingState.invoices.map((inv) => (
                <tr key={inv.id} className="hover:bg-slate-50/70">
                  <td className="py-3.5 px-5 font-mono font-semibold text-[#0B3B60]">{inv.id}</td>
                  <td className="py-3.5 px-5 text-slate-600">{inv.date}</td>
                  <td className="py-3.5 px-5">
                    <p className="font-semibold text-[#0B3B60]">{inv.plan}</p>
                    <p className="text-[11px] text-slate-500">{inv.period}</p>
                  </td>
                  <td className="py-3.5 px-5 font-bold text-[#0B3B60] tabular-nums">
                    {formatINR(inv.amount)}
                  </td>
                  <td className="py-3.5 px-5">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        inv.status === 'Paid'
                          ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                          : 'bg-blue-50 text-[#1A6B8E] border border-blue-200'
                      }`}
                    >
                      {inv.status}
                    </span>
                  </td>
                  <td className="py-3.5 px-5 text-right">
                    <button
                      type="button"
                      onClick={() => handleDownloadInvoice(inv.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700 font-semibold"
                    >
                      <Download className="w-3 h-3" />
                      <span>Download</span>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
