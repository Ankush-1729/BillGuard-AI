import { useMemo } from 'react';
import {
  ResponsiveContainer,
  ComposedChart,
  Bar,
  Line,
  AreaChart,
  Area,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { Info, Clock, TrendingUp, Users, Receipt } from 'lucide-react';
import { useAppContext } from '../../context/AppContext';
import { formatINR } from '../../utils/format';

const PIE_COLORS = ['#1A6B8E', '#10B981'];

export function CombinedAnalyticsPage() {
  const { dateRange, backendMode, backendAnalytics } = useAppContext();
  const isLive = backendMode === 'api' && Boolean(backendAnalytics);

  const snapshot = useMemo(() => {
    if (isLive && backendAnalytics) {
      return {
        totalVisitors: backendAnalytics.total_visitors,
        totalSales: backendAnalytics.total_sales,
        posTransactions: backendAnalytics.transaction_count,
        avgTransactionValue: backendAnalytics.avg_transaction_value,
        pos1Sales: backendAnalytics.pos_breakdown[0]?.sales ?? 0,
        pos2Sales: backendAnalytics.pos_breakdown[1]?.sales ?? 0,
        entriesCount: backendAnalytics.total_entries,
        exitsCount: backendAnalytics.total_exits,
        currentOccupancy: backendAnalytics.current_occupancy,
        peakWindow: backendAnalytics.peak_window,
        salesPerVisitor: backendAnalytics.sales_per_visitor,
        series:
          dateRange === 'today' ? backendAnalytics.hourly : backendAnalytics.daily,
        dailySeries: backendAnalytics.daily,
      };
    }
    return {
      totalVisitors: 0,
      totalSales: 0,
      posTransactions: 0,
      avgTransactionValue: 0,
      pos1Sales: 0,
      pos2Sales: 0,
      entriesCount: 0,
      exitsCount: 0,
      currentOccupancy: 0,
      peakWindow: '—',
      salesPerVisitor: 0,
      series: [],
      dailySeries: [],
    };
  }, [isLive, backendAnalytics, dateRange]);

  const xKey = dateRange === 'today' ? 'hour' : 'label';
  const posSplitData =
    isLive && backendAnalytics && backendAnalytics.pos_breakdown.length > 0
      ? backendAnalytics.pos_breakdown.map((p) => ({
          name: `${p.terminal_label} (${p.provider_name})`,
          value: p.sales,
        }))
      : [
          { name: 'POS 1', value: snapshot.pos1Sales },
          { name: 'POS 2', value: snapshot.pos2Sales },
        ];

  return (
    <div className="space-y-6">
      <div className="rounded-2xl bg-white border border-slate-200 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 text-xs text-slate-600">
          <Info className="w-4 h-4 text-[#1A6B8E] shrink-0" />
          <span>
            <strong className="text-[#0B3B60]">Methodology Disclaimer:</strong> POS transactions represent completed checkout events and are{' '}
            <strong className="text-[#0B3B60]">not necessarily unique customers</strong>.
          </span>
        </div>
        <span className="inline-flex items-center rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-700">
          Live Database Analytics • Occupancy: {snapshot.currentOccupancy}
        </span>
      </div>

      {/* Top Combined KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-2xl bg-white border border-slate-200 p-5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Visitors vs Transactions</span>
            <Users className="w-4 h-4 text-[#1A6B8E]" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0B3B60] tabular-nums">
            {snapshot.totalVisitors} vs {snapshot.posTransactions}
          </p>
          <p className="text-xs text-slate-500 mt-1">Camera entries vs POS checkouts</p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Sales per Visitor</span>
            <TrendingUp className="w-4 h-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#1A6B8E] tabular-nums">
            {formatINR(snapshot.salesPerVisitor)}
          </p>
          <p className="text-xs text-slate-500 mt-1">Total sales / total visitors</p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Combined POS Revenue</span>
            <Receipt className="w-4 h-4 text-indigo-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0B3B60] tabular-nums">
            {formatINR(snapshot.totalSales)}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Avg ticket {formatINR(snapshot.avgTransactionValue)}
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-5">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Peak Business Hours</span>
            <Clock className="w-4 h-4 text-amber-600" />
          </div>
          <p className="mt-2 text-xl font-bold text-[#0B3B60]">{snapshot.peakWindow}</p>
          <p className="text-xs text-slate-500 mt-1">Highest concurrent demand</p>
        </div>
      </div>

      {/* Hourly / Period Visitor & Revenue Comparison */}
      <div className="rounded-2xl bg-white border border-slate-200 p-6">
        <div className="mb-4">
          <h2 className="text-base font-bold text-[#0B3B60]">
            Visitor Traffic &amp; Revenue Correlation
          </h2>
          <p className="text-xs text-slate-500">
            Compare footfall volume, checkout transaction count, and combined revenue side by side
          </p>
        </div>
        <div className="h-80 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={snapshot.series}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: '#64748B' }} />
              <YAxis yAxisId="left" tick={{ fontSize: 11, fill: '#64748B' }} />
              <YAxis
                yAxisId="right"
                orientation="right"
                tick={{ fontSize: 11, fill: '#64748B' }}
                tickFormatter={(v) => `₹${Math.round(v / 1000)}k`}
              />
              <Tooltip
                contentStyle={{
                  borderRadius: '12px',
                  border: '1px solid #E2E8F0',
                  fontSize: '12px',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              <Bar yAxisId="left" dataKey="visitors" name="Visitors" fill="#1A6B8E" radius={[4, 4, 0, 0]} />
              <Bar yAxisId="left" dataKey="transactions" name="Transactions" fill="#94A3B8" radius={[4, 4, 0, 0]} />
              <Line
                yAxisId="right"
                type="monotone"
                dataKey="totalSales"
                name="Total Sales (₹)"
                stroke="#10B981"
                strokeWidth={2.5}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* POS 1 vs POS 2 Contribution + Daily Sales Trends */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 rounded-2xl bg-white border border-slate-200 p-6">
          <h3 className="text-base font-bold text-[#0B3B60]">POS 1 vs POS 2 Contribution</h3>
          <p className="text-xs text-slate-500 mb-4">Share of total revenue across both terminals</p>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={posSplitData}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={58}
                  outerRadius={88}
                  paddingAngle={4}
                >
                  {posSplitData.map((entry, idx) => (
                    <Cell key={entry.name} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip formatter={(v: number) => formatINR(v)} />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="lg:col-span-7 rounded-2xl bg-white border border-slate-200 p-6">
          <h3 className="text-base font-bold text-[#0B3B60]">Daily Sales Trends</h3>
          <p className="text-xs text-slate-500 mb-4">Daily combined POS revenue trajectory</p>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={snapshot.dailySeries}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                <YAxis
                  tick={{ fontSize: 11, fill: '#64748B' }}
                  tickFormatter={(v) => `₹${Math.round(v / 1000)}k`}
                />
                <Tooltip formatter={(v: number) => formatINR(v)} />
                <Area
                  type="monotone"
                  dataKey="totalSales"
                  name="Daily Sales (₹)"
                  stroke="#1A6B8E"
                  fill="#DBEAFE"
                  strokeWidth={2.5}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
