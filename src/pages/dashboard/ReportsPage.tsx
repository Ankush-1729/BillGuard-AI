import { useEffect, useMemo, useState } from 'react';
import { Download, FileText, BarChart3, Users, CreditCard } from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { useAppContext } from '../../context/AppContext';
import { BackendAnalyticsSummary, backendApi } from '../../services/apiClient';
import { formatINR } from '../../utils/format';
import { DateRangeKey } from '../../types';

export function ReportsPage() {
  const { selectedLocationId, backendMode, liveRevision } = useAppContext();
  const [cadence, setCadence] = useState<'daily' | 'weekly' | 'monthly'>('daily');
  const [exportNotice, setExportNotice] = useState<string | null>(null);
  const [reportData, setReportData] = useState<BackendAnalyticsSummary | null>(null);

  const rangeMap: Record<'daily' | 'weekly' | 'monthly', DateRangeKey> = {
    daily: 'today',
    weekly: '7d',
    monthly: '30d',
  };

  useEffect(() => {
    if (backendMode !== 'api') return;
    backendApi
      .getDashboardSummary(selectedLocationId, rangeMap[cadence])
      .then(setReportData)
      .catch(() => {});
  }, [backendMode, selectedLocationId, cadence, liveRevision]);

  const snapshot = useMemo(() => {
    if (!reportData) {
      return {
        totalVisitors: 0,
        entriesCount: 0,
        exitsCount: 0,
        totalSales: 0,
        posTransactions: 0,
        avgTransactionValue: 0,
        pos1Sales: 0,
        pos2Sales: 0,
        series: [],
      };
    }
    return {
      totalVisitors: reportData.total_visitors,
      entriesCount: reportData.total_entries,
      exitsCount: reportData.total_exits,
      totalSales: reportData.total_sales,
      posTransactions: reportData.transaction_count,
      avgTransactionValue: reportData.avg_transaction_value,
      pos1Sales: reportData.pos_breakdown[0]?.sales ?? 0,
      pos2Sales: reportData.pos_breakdown[1]?.sales ?? 0,
      series: cadence === 'daily' ? reportData.hourly : reportData.daily,
    };
  }, [reportData, cadence]);

  const labelKey = cadence === 'daily' ? 'hour' : 'label';

  const handleExportCsv = () => {
    const headers = ['Period', 'Visitors', 'Entries', 'Exits', 'POS 1 Sales', 'POS 2 Sales', 'Total Sales', 'Transactions'];
    const rows = snapshot.series.map((row) => [
      'hour' in row ? row.hour : row.label,
      row.visitors,
      row.entries,
      row.exits,
      row.pos1Sales,
      row.pos2Sales,
      row.totalSales,
      row.transactions,
    ]);

    const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `billguard-ai-${cadence}-report.csv`;
    a.click();
    URL.revokeObjectURL(url);
    setExportNotice(`Downloaded ${cadence} report as CSV.`);
  };

  const handleExportPdf = () => {
    setExportNotice('Prepared print-ready PDF view.');
    window.print();
  };

  return (
    <div className="space-y-6">
      {/* Controls & Export Bar */}
      <div className="rounded-2xl bg-white border border-slate-200 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="inline-flex rounded-xl bg-[#F8FAFC] p-1 border border-slate-200">
            {(
              [
                { key: 'daily', label: 'Daily Report' },
                { key: 'weekly', label: 'Weekly Report' },
                { key: 'monthly', label: 'Monthly Report' },
              ] as const
            ).map((tab) => (
              <button
                key={tab.key}
                type="button"
                onClick={() => setCadence(tab.key)}
                className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                  cadence === tab.key
                    ? 'bg-white text-[#0B3B60] shadow-2xs'
                    : 'text-slate-500 hover:text-[#0B3B60]'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
          <span className="inline-flex items-center rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-700">
            Live Database Report
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleExportCsv}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-[#0B3B60]"
          >
            <Download className="w-3.5 h-3.5 text-[#1A6B8E]" />
            <span>Export CSV</span>
          </button>
          <button
            type="button"
            onClick={handleExportPdf}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#0B3B60] hover:bg-[#182749] text-white text-xs font-semibold"
          >
            <FileText className="w-3.5 h-3.5" />
            <span>Export PDF</span>
          </button>
        </div>
      </div>

      {exportNotice && (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-2.5 text-xs text-emerald-900 flex items-center justify-between">
          <span>{exportNotice}</span>
          <button
            type="button"
            onClick={() => setExportNotice(null)}
            className="font-semibold underline"
          >
            Close
          </button>
        </div>
      )}

      {/* Report Summary Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="rounded-2xl bg-white border border-slate-200 p-5">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <Users className="w-4 h-4 text-[#1A6B8E]" />
            <span>Visitor Report Total</span>
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0B3B60] tabular-nums">
            {snapshot.totalVisitors.toLocaleString('en-IN')}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Entries: {snapshot.entriesCount.toLocaleString('en-IN')} • Exits:{' '}
            {snapshot.exitsCount.toLocaleString('en-IN')}
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-5">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <BarChart3 className="w-4 h-4 text-emerald-600" />
            <span>Sales Report Total</span>
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0B3B60] tabular-nums">
            {formatINR(snapshot.totalSales)}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            {snapshot.posTransactions.toLocaleString('en-IN')} transactions • Avg{' '}
            {formatINR(snapshot.avgTransactionValue)}
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-5">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <CreditCard className="w-4 h-4 text-indigo-600" />
            <span>POS Comparison</span>
          </div>
          <p className="mt-2 text-lg font-bold text-[#0B3B60] tabular-nums">
            {formatINR(snapshot.pos1Sales)} / {formatINR(snapshot.pos2Sales)}
          </p>
          <p className="text-xs text-slate-500 mt-1">POS 1 vs POS 2 revenue split</p>
        </div>
      </div>

      {/* POS & Visitor Comparison Chart */}
      <div className="rounded-2xl bg-white border border-slate-200 p-6">
        <h3 className="text-base font-bold text-[#0B3B60] mb-1">
          POS 1 vs POS 2 Comparative Breakdown
        </h3>
        <p className="text-xs text-slate-500 mb-4">
          {cadence.charAt(0).toUpperCase() + cadence.slice(1)} revenue split across integrated terminals
        </p>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={snapshot.series}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis dataKey={labelKey} tick={{ fontSize: 11, fill: '#64748B' }} />
              <YAxis
                tick={{ fontSize: 11, fill: '#64748B' }}
                tickFormatter={(v) => `₹${Math.round(v / 1000)}k`}
              />
              <Tooltip formatter={(v: number) => formatINR(v)} />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              <Bar dataKey="pos1Sales" name="POS 1 Sales (₹)" fill="#1A6B8E" radius={[4, 4, 0, 0]} />
              <Bar dataKey="pos2Sales" name="POS 2 Sales (₹)" fill="#10B981" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Granular Table */}
      <div className="rounded-2xl bg-white border border-slate-200 overflow-hidden shadow-2xs">
        <div className="px-6 py-4 border-b border-slate-100">
          <h3 className="text-sm font-bold text-[#0B3B60]">Detailed Breakdown</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <th className="py-3 px-5">Period</th>
                <th className="py-3 px-5">Visitors</th>
                <th className="py-3 px-5">Entries / Exits</th>
                <th className="py-3 px-5">POS 1</th>
                <th className="py-3 px-5">POS 2</th>
                <th className="py-3 px-5">Total Sales</th>
                <th className="py-3 px-5">Transactions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {snapshot.series.map((row) => {
                const key = 'hour' in row ? row.hour : row.label;
                return (
                  <tr key={key} className="hover:bg-slate-50/70">
                    <td className="py-3 px-5 font-semibold text-[#0B3B60]">{key}</td>
                    <td className="py-3 px-5 tabular-nums">{row.visitors.toLocaleString('en-IN')}</td>
                    <td className="py-3 px-5 tabular-nums text-slate-600">
                      {row.entries} / {row.exits}
                    </td>
                    <td className="py-3 px-5 tabular-nums text-[#1A6B8E] font-medium">
                      {formatINR(row.pos1Sales)}
                    </td>
                    <td className="py-3 px-5 tabular-nums text-emerald-700 font-medium">
                      {formatINR(row.pos2Sales)}
                    </td>
                    <td className="py-3 px-5 tabular-nums font-bold text-[#0B3B60]">
                      {formatINR(row.totalSales)}
                    </td>
                    <td className="py-3 px-5 tabular-nums">{row.transactions}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
