import { useEffect, useMemo, useState } from 'react';
import {
  ArrowDownUp,
  ArrowUpRight,
  Camera,
  CreditCard,
  IndianRupee,
  Info,
  Receipt,
  Search,
  Settings2,
  SlidersHorizontal,
  TrendingUp,
  Users,
  Eye,
  Plug,
  Clock,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  ComposedChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { useAppContext } from '../../context/AppContext';
import { backendApi } from '../../services/apiClient';
import { formatINR } from '../../utils/format';
import {
  DeviceActionModal,
  DeviceModalMode,
} from '../../components/dashboard/DeviceActionModal';
import { DateRangeKey, ManagedDevice } from '../../types';

type SortField = 'timestamp' | 'amount' | 'id';

export function OverviewPage() {
  const {
    selectedLocationId,
    dateRange,
    setDateRange,
    devices,
    transactions,
    locations,
    backendMode,
    backendAnalytics,
    liveRevision,
    wsStatus,
  } = useAppContext();

  const [liveOcc, setLiveOcc] = useState<any>(null);

  useEffect(() => {
    if (backendMode !== 'api') return;
    const locArg = selectedLocationId !== 'all' && /^\d+$/.test(selectedLocationId) ? selectedLocationId : undefined;
    backendApi.getLiveOccupancy(locArg).then(setLiveOcc).catch(() => {});
  }, [backendMode, selectedLocationId, liveRevision]);

  const isLiveCamera = backendMode === 'api' && Boolean(backendAnalytics?.has_live_camera || liveOcc?.has_live_hardware);
  const isLivePos = backendMode === 'api' && Boolean(backendAnalytics?.has_live_pos);

  const snapshot = useMemo(() => {
    if (backendMode === 'api' && backendAnalytics) {
      return {
        totalVisitors: backendAnalytics.total_visitors,
        visitorDelta: `Inside now: ${liveOcc?.total_people_inside ?? backendAnalytics.current_occupancy ?? 0}`,
        totalSales: backendAnalytics.total_sales,
        salesDelta: `${backendAnalytics.transaction_count} completed txns`,
        posTransactions: backendAnalytics.transaction_count,
        txDelta: `${backendAnalytics.pos_breakdown.length} terminal(s)`,
        avgTransactionValue: backendAnalytics.avg_transaction_value,
        atvDelta: 'Real DB average',
        pos1Sales: backendAnalytics.pos_breakdown[0]?.sales ?? 0,
        pos2Sales: backendAnalytics.pos_breakdown[1]?.sales ?? 0,
        entriesCount: backendAnalytics.total_entries,
        exitsCount: backendAnalytics.total_exits,
        peakWindow: backendAnalytics.peak_window,
        salesPerVisitor: backendAnalytics.sales_per_visitor,
        series:
          dateRange === 'today'
            ? backendAnalytics.hourly
            : backendAnalytics.daily,
      };
    }
    return {
      totalVisitors: 0,
      visitorDelta: 'Inside now: 0',
      totalSales: 0,
      salesDelta: '0 txns',
      posTransactions: 0,
      txDelta: '0 terminals',
      avgTransactionValue: 0,
      atvDelta: '—',
      pos1Sales: 0,
      pos2Sales: 0,
      entriesCount: 0,
      exitsCount: 0,
      peakWindow: '—',
      salesPerVisitor: 0,
      series: [],
    };
  }, [backendMode, backendAnalytics, liveOcc, dateRange]);

  const xKey = dateRange === 'today' ? 'hour' : 'label';

  const [visitorChartMode, setVisitorChartMode] = useState<'bar' | 'line'>('bar');
  const [modalDevice, setModalDevice] = useState<ManagedDevice | null>(null);
  const [modalMode, setModalMode] = useState<DeviceModalMode>(null);

  const [txnSearch, setTxnSearch] = useState('');
  const [posFilter, setPosFilter] = useState<'ALL' | 'POS 1' | 'POS 2'>('ALL');
  const [statusFilter, setStatusFilter] = useState<'ALL' | 'Completed' | 'Pending' | 'Refunded'>('ALL');
  const [sortField, setSortField] = useState<SortField>('timestamp');
  const [sortAsc, setSortAsc] = useState(false);

  const featuredDevices = useMemo(() => {
    const scoped = devices.filter((d) =>
      selectedLocationId === 'all' ? true : d.locationId === selectedLocationId
    );
    const liveOrOnline = scoped.filter((d) => d.status === 'Online');
    const pool = [...liveOrOnline, ...scoped.filter((d) => d.status !== 'Online')];
    return pool.slice(0, 3);
  }, [devices, selectedLocationId]);

  const filteredTransactions = useMemo(() => {
    return transactions
      .filter((t) =>
        selectedLocationId === 'all' ? true : t.locationId === selectedLocationId
      )
      .filter((t) => (posFilter === 'ALL' ? true : t.posSource === posFilter))
      .filter((t) => (statusFilter === 'ALL' ? true : t.status === statusFilter))
      .filter((t) => {
        if (!txnSearch.trim()) return true;
        const q = txnSearch.toLowerCase();
        return (
          t.id.toLowerCase().includes(q) ||
          t.posSource.toLowerCase().includes(q) ||
          t.paymentMethod.toLowerCase().includes(q)
        );
      })
      .sort((a, b) => {
        let cmp = 0;
        if (sortField === 'amount') cmp = a.amount - b.amount;
        else if (sortField === 'id') cmp = a.id.localeCompare(b.id);
        else cmp = a.sortTimestamp - b.sortTimestamp;
        return sortAsc ? cmp : -cmp;
      });
  }, [transactions, selectedLocationId, posFilter, statusFilter, txnSearch, sortField, sortAsc]);

  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortAsc((prev) => !prev);
    } else {
      setSortField(field);
      setSortAsc(false);
    }
  };

  const selectedLocationName =
    selectedLocationId === 'all'
      ? `All Locations (${locations.length})`
      : locations.find((l) => l.id === selectedLocationId)?.name || 'Selected Location';

  const pos1Pct =
    snapshot.totalSales > 0
      ? Math.round((snapshot.pos1Sales / snapshot.totalSales) * 100)
      : 0;
  const pos2Pct = 100 - pos1Pct;

  return (
    <div className="space-y-6">
      {/* Live Telemetry Status Bar */}
      <div className="rounded-xl bg-white border border-slate-200 px-4 py-3 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex items-start sm:items-center gap-2.5 text-xs text-slate-600">
          <Info className="w-4 h-4 text-[#1A6B8E] shrink-0 mt-0.5 sm:mt-0" />
          <span>
            <strong className="text-[#0B3B60]">Database Telemetry:</strong> Showing live records for{' '}
            <span className="font-semibold text-[#0B3B60]">{selectedLocationName}</span> • Inside now:{' '}
            <span className="font-semibold text-emerald-700">
              {liveOcc?.total_people_inside ?? backendAnalytics?.current_occupancy ?? 0}
            </span>
            {wsStatus === 'connected' ? ' • Real-Time WebSocket' : ''}
          </span>
        </div>

        <span
          className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] font-semibold shrink-0 ${
            isLiveCamera
              ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
              : 'border-slate-200 bg-slate-50 text-slate-600'
          }`}
        >
          {isLiveCamera ? 'Live Camera Connected' : 'Awaiting Camera Events'}
        </span>
      </div>

      {/* C. FOUR MAIN KPI CARDS */}
      <section aria-label="Key Performance Indicators" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {[
          {
            title: 'Total Visitors',
            value: snapshot.totalVisitors.toLocaleString('en-IN'),
            delta: snapshot.visitorDelta,
            icon: Users,
            sub: `${snapshot.entriesCount} entries • ${snapshot.exitsCount} exits`,
            isLive: isLiveCamera,
          },
          {
            title: 'Total Sales',
            value: formatINR(snapshot.totalSales),
            delta: snapshot.salesDelta,
            icon: IndianRupee,
            sub: `POS 1 + POS 2 combined`,
            isLive: isLivePos,
          },
          {
            title: 'POS Transactions',
            value: snapshot.posTransactions.toLocaleString('en-IN'),
            delta: snapshot.txDelta,
            icon: Receipt,
            sub: `Across POS terminals`,
            isLive: isLivePos,
          },
          {
            title: 'Average Transaction Value',
            value: formatINR(snapshot.avgTransactionValue),
            delta: snapshot.atvDelta,
            icon: TrendingUp,
            sub: `Sales / POS transactions`,
            isLive: isLivePos,
          },
        ].map((kpi) => (
          <div
            key={kpi.title}
            className="rounded-xl bg-white border border-slate-200 p-5"
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="flex items-center gap-2">
                  <p className="text-xs font-medium text-slate-500">{kpi.title}</p>
                  <span
                    className={`text-[10px] font-medium px-1.5 py-0.5 rounded ${
                      kpi.isLive
                        ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        : 'bg-slate-100 text-slate-500'
                    }`}
                  >
                    {kpi.isLive ? 'Live' : 'DB'}
                  </span>
                </div>
                <p className="mt-2 text-2xl sm:text-3xl font-bold text-[#0B3B60] tabular-nums tracking-tight">
                  {kpi.value}
                </p>
              </div>
              <div className="w-9 h-9 rounded-lg bg-slate-100 text-slate-600 flex items-center justify-center shrink-0">
                <kpi.icon className="w-4 h-4" />
              </div>
            </div>
            <div className="mt-3 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
              <span className="inline-flex items-center font-medium text-emerald-700">
                <ArrowUpRight className="w-3.5 h-3.5 mr-0.5" />
                {kpi.delta}
              </span>
              <span className="text-slate-400 truncate">{kpi.sub}</span>
            </div>
          </div>
        ))}
      </section>

      {/* D. VISITOR ANALYTICS & E. SALES ANALYTICS */}
      <section className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        {/* Visitor Analytics Chart (7 cols) */}
        <div className="xl:col-span-7 rounded-xl bg-white border border-slate-200 p-5 sm:p-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-5">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base font-semibold text-[#0B3B60]">Visitor Analytics</h2>
                {isLiveCamera ? (
                  <span className="text-[11px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 rounded px-2 py-0.5">
                    Live Camera Feed
                  </span>
                ) : (
                  <span className="text-[11px] font-medium text-slate-600 bg-slate-100 rounded px-2 py-0.5">
                    Database Feed
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-500 mt-0.5">
                Entries, exits &amp; peak visitor hours • Peak: <span className="font-semibold text-[#0B3B60]">{snapshot.peakWindow}</span>
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-lg bg-slate-100 p-0.5 border border-slate-200">
                {(
                  [
                    { key: 'today', label: 'Today' },
                    { key: '7d', label: '7 Days' },
                    { key: '30d', label: '30 Days' },
                  ] as { key: DateRangeKey; label: string }[]
                ).map((item) => (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => setDateRange(item.key)}
                    className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
                      dateRange === item.key
                        ? 'bg-white text-[#0B3B60] shadow-2xs'
                        : 'text-slate-500 hover:text-[#0B3B60]'
                    }`}
                  >
                    {item.label}
                  </button>
                ))}
              </div>

              <div className="inline-flex rounded-lg bg-slate-100 p-0.5 border border-slate-200">
                <button
                  type="button"
                  onClick={() => setVisitorChartMode('bar')}
                  className={`px-2.5 py-1 rounded-md text-xs font-medium ${
                    visitorChartMode === 'bar'
                      ? 'bg-white text-[#0B3B60] shadow-2xs'
                      : 'text-slate-500'
                  }`}
                >
                  Bar
                </button>
                <button
                  type="button"
                  onClick={() => setVisitorChartMode('line')}
                  className={`px-2.5 py-1 rounded-md text-xs font-medium ${
                    visitorChartMode === 'line'
                      ? 'bg-white text-[#0B3B60] shadow-2xs'
                      : 'text-slate-500'
                  }`}
                >
                  Line
                </button>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-3 mb-4">
            <div className="rounded-lg bg-[#F8FAFC] px-3 py-2 border border-slate-200">
              <p className="text-[11px] text-slate-500">Total Entries</p>
              <p className="text-sm font-bold text-[#0B3B60] tabular-nums">
                {snapshot.entriesCount.toLocaleString('en-IN')}
              </p>
            </div>
            <div className="rounded-lg bg-[#F8FAFC] px-3 py-2 border border-slate-200">
              <p className="text-[11px] text-slate-500">Total Exits</p>
              <p className="text-sm font-bold text-[#0B3B60] tabular-nums">
                {snapshot.exitsCount.toLocaleString('en-IN')}
              </p>
            </div>
            <div className="rounded-lg bg-[#F8FAFC] px-3 py-2 border border-slate-200">
              <p className="text-[11px] text-slate-500">Peak Window</p>
              <p className="text-sm font-semibold text-[#1A6B8E] truncate">{snapshot.peakWindow}</p>
            </div>
          </div>

          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              {visitorChartMode === 'bar' ? (
                <BarChart data={snapshot.series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: '#64748B' }} />
                  <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                  <Tooltip
                    contentStyle={{
                      borderRadius: '8px',
                      border: '1px solid #E2E8F0',
                      fontSize: '12px',
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '12px' }} />
                  <Bar dataKey="entries" name="Entries" fill="#1A6B8E" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="exits" name="Exits" fill="#94A3B8" radius={[3, 3, 0, 0]} />
                </BarChart>
              ) : (
                <LineChart data={snapshot.series}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: '#64748B' }} />
                  <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                  <Tooltip
                    contentStyle={{
                      borderRadius: '8px',
                      border: '1px solid #E2E8F0',
                      fontSize: '12px',
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '12px' }} />
                  <Line
                    type="monotone"
                    dataKey="entries"
                    name="Entries"
                    stroke="#1A6B8E"
                    strokeWidth={2}
                    dot={{ r: 3 }}
                  />
                  <Line
                    type="monotone"
                    dataKey="exits"
                    name="Exits"
                    stroke="#64748B"
                    strokeWidth={2}
                    dot={{ r: 3 }}
                  />
                </LineChart>
              )}
            </ResponsiveContainer>
          </div>
        </div>

        {/* Sales Analytics (5 cols) */}
        <div className="xl:col-span-5 rounded-xl bg-white border border-slate-200 p-5 sm:p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between gap-2 mb-4">
              <div>
                <h2 className="text-base font-semibold text-[#0B3B60]">Sales Analytics</h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Combined &amp; POS-wise revenue comparison
                </p>
              </div>
              <span className="text-[11px] font-medium text-slate-600 bg-slate-100 rounded px-2 py-0.5">
                {isLivePos ? 'Live POS' : 'POS Feed'}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3 mb-4">
              <div className="rounded-lg bg-[#0B3B60] text-white p-3.5 col-span-2 flex items-center justify-between">
                <div>
                  <p className="text-[11px] text-slate-300">Total Combined Sales</p>
                  <p className="text-xl font-bold tabular-nums mt-0.5">
                    {formatINR(snapshot.totalSales)}
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-[11px] text-slate-300">Transactions / Avg</p>
                  <p className="text-sm font-semibold tabular-nums mt-0.5">
                    {snapshot.posTransactions} txns • {formatINR(snapshot.avgTransactionValue)}
                  </p>
                </div>
              </div>

              <div className="rounded-lg bg-[#F8FAFC] border border-slate-200 p-3">
                <p className="text-[11px] font-medium text-slate-500">POS 1 Sales</p>
                <p className="text-lg font-bold text-[#1A6B8E] tabular-nums mt-0.5">
                  {formatINR(snapshot.pos1Sales)}
                </p>
                <p className="text-[11px] text-slate-500 mt-0.5">{pos1Pct}% contribution</p>
              </div>

              <div className="rounded-lg bg-[#F8FAFC] border border-slate-200 p-3">
                <p className="text-[11px] font-medium text-slate-500">POS 2 Sales</p>
                <p className="text-lg font-bold text-[#2E8B57] tabular-nums mt-0.5">
                  {formatINR(snapshot.pos2Sales)}
                </p>
                <p className="text-[11px] text-slate-500 mt-0.5">{pos2Pct}% contribution</p>
              </div>
            </div>
          </div>

          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={snapshot.series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey={xKey} tick={{ fontSize: 10, fill: '#64748B' }} />
                <YAxis
                  tick={{ fontSize: 10, fill: '#64748B' }}
                  tickFormatter={(v) => `₹${Math.round(v / 1000)}k`}
                />
                <Tooltip
                  formatter={(value: number) => formatINR(value)}
                  contentStyle={{
                    borderRadius: '8px',
                    border: '1px solid #E2E8F0',
                    fontSize: '12px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Bar dataKey="pos1Sales" name="POS 1 Sales" stackId="a" fill="#1A6B8E" />
                <Bar
                  dataKey="pos2Sales"
                  name="POS 2 Sales"
                  stackId="a"
                  fill="#2E8B57"
                  radius={[3, 3, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>

      {/* F. DEVICE CONNECTION PANEL */}
      <section aria-label="Device Connection Panel">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-base font-semibold text-[#0B3B60]">Device Connection Panel</h2>
            <p className="text-xs text-slate-500">
              Registered cameras and POS terminals synchronized with FastAPI.
            </p>
          </div>
          {isLiveCamera ? (
            <span className="text-[11px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 rounded px-2.5 py-1">
              Live Device Connected
            </span>
          ) : (
            <span className="text-[11px] font-medium text-slate-600 bg-slate-100 border border-slate-200 rounded px-2.5 py-1">
              {featuredDevices.length} Registered
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {featuredDevices.map((dev) => (
            <div
              key={dev.id}
              className="rounded-xl bg-white border border-slate-200 p-5 flex flex-col justify-between"
            >
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <div className="w-9 h-9 rounded-lg bg-slate-100 border border-slate-200 text-[#0B3B60] flex items-center justify-center shrink-0">
                      {dev.kind === 'camera' ? (
                        <Camera className="w-4 h-4" />
                      ) : (
                        <CreditCard className="w-4 h-4" />
                      )}
                    </div>
                    <div>
                      <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        {dev.kind === 'camera' ? 'AI CAMERA' : 'POS TERMINAL'}
                      </p>
                      <p className="text-sm font-bold font-mono text-[#0B3B60]">{dev.id}</p>
                    </div>
                  </div>
                  <span
                    className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                      dev.status === 'Online'
                        ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                        : 'bg-amber-50 border-amber-200 text-amber-800'
                    }`}
                  >
                    {dev.status}
                  </span>
                </div>

                <div className="mt-4 space-y-1.5 text-xs">
                  {dev.kind === 'camera' ? (
                    <>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Device type:</span>
                        <span className="font-medium text-[#0B3B60]">{dev.deviceType}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Location:</span>
                        <span className="font-medium text-[#0B3B60]">{dev.zone}</span>
                      </div>
                    </>
                  ) : (
                    <>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Provider:</span>
                        <span className="font-medium text-[#0B3B60]">{dev.providerOrModel}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Location:</span>
                        <span className="font-medium text-[#0B3B60]">{dev.locationName}</span>
                      </div>
                    </>
                  )}
                </div>
              </div>

              <div className="mt-5 pt-4 border-t border-slate-100 grid grid-cols-3 gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setModalDevice(dev);
                    setModalMode('view');
                  }}
                  className="inline-flex items-center justify-center gap-1 py-1.5 px-2 rounded-lg border border-slate-200 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Eye className="w-3 h-3" />
                  <span>View</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setModalDevice(dev);
                    setModalMode('connect');
                  }}
                  className="inline-flex items-center justify-center gap-1 py-1.5 px-2 rounded-lg bg-[#0B3B60] hover:bg-[#1E293B] text-[11px] font-medium text-white"
                >
                  <Plug className="w-3 h-3" />
                  <span>Connect</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setModalDevice(dev);
                    setModalMode('configure');
                  }}
                  className="inline-flex items-center justify-center gap-1 py-1.5 px-2 rounded-lg border border-slate-200 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Settings2 className="w-3 h-3" />
                  <span>Configure</span>
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* G. COMBINED BUSINESS ANALYTICS */}
      <section className="rounded-xl bg-white border border-slate-200 p-5 sm:p-6 space-y-5">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-base font-semibold text-[#0B3B60]">Combined Business Analytics</h2>
              <span className="text-[11px] font-medium text-slate-600 bg-slate-100 rounded px-2 py-0.5">
                Camera + POS
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              Unified view correlating camera footfall with POS 1 &amp; POS 2 checkout performance
            </p>
          </div>
          <div className="inline-flex items-center gap-1.5 text-xs font-medium text-[#0B3B60] bg-[#F8FAFC] border border-slate-200 px-3 py-1.5 rounded-lg">
            <Clock className="w-3.5 h-3.5 text-slate-500" />
            <span>Peak Business Hours: {snapshot.peakWindow}</span>
          </div>
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="rounded-lg bg-[#F8FAFC] border border-slate-200 p-4">
            <p className="text-xs text-slate-500">Visitors vs Transactions</p>
            <p className="text-lg font-bold text-[#0B3B60] tabular-nums mt-1">
              {snapshot.totalVisitors} : {snapshot.posTransactions}
            </p>
            <p className="text-[11px] text-slate-500 mt-1">
              {snapshot.totalVisitors > 0
                ? `${Math.round((snapshot.posTransactions / snapshot.totalVisitors) * 100)}% txn-to-visitor ratio`
                : '—'}
            </p>
          </div>
          <div className="rounded-lg bg-[#F8FAFC] border border-slate-200 p-4">
            <p className="text-xs text-slate-500">Sales per Visitor</p>
            <p className="text-lg font-bold text-[#1A6B8E] tabular-nums mt-1">
              {formatINR(snapshot.salesPerVisitor)}
            </p>
            <p className="text-[11px] text-slate-500 mt-1">Combined POS / total visitors</p>
          </div>
          <div className="rounded-lg bg-[#F8FAFC] border border-slate-200 p-4">
            <p className="text-xs text-slate-500">POS 1 vs POS 2 Split</p>
            <p className="text-lg font-bold text-[#0B3B60] tabular-nums mt-1">
              {pos1Pct}% / {pos2Pct}%
            </p>
            <p className="text-[11px] text-slate-500 mt-1">
              {formatINR(snapshot.pos1Sales)} vs {formatINR(snapshot.pos2Sales)}
            </p>
          </div>
          <div className="rounded-lg bg-[#F8FAFC] border border-slate-200 p-4">
            <p className="text-xs text-slate-500">Peak Business Hour</p>
            <p className="text-lg font-bold text-[#2E8B57] mt-1">{snapshot.peakWindow}</p>
            <p className="text-[11px] text-slate-500 mt-1">Highest concurrent footfall &amp; sales</p>
          </div>
        </div>

        <div className="h-72 w-full">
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
                  borderRadius: '8px',
                  border: '1px solid #E2E8F0',
                  fontSize: '12px',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              <Area
                yAxisId="left"
                type="monotone"
                dataKey="visitors"
                name="Visitors (Camera)"
                fill="#E2E8F0"
                stroke="#1A6B8E"
                strokeWidth={2}
              />
              <Bar
                yAxisId="left"
                dataKey="transactions"
                name="POS Transactions"
                fill="#0B3B60"
                radius={[3, 3, 0, 0]}
                barSize={16}
              />
              <Line
                yAxisId="right"
                type="monotone"
                dataKey="totalSales"
                name="Revenue (₹)"
                stroke="#2E8B57"
                strokeWidth={2}
                dot={{ r: 3 }}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        <div className="rounded-lg bg-[#F8FAFC] border border-slate-200 p-3.5 flex items-start gap-2.5 text-xs text-slate-600">
          <Info className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
          <p>
            <strong className="text-[#0B3B60]">Analytics Note:</strong> POS transaction counts reflect completed checkout events and are{' '}
            <span className="font-semibold text-[#0B3B60]">not necessarily unique customers</span>—a single visitor may complete multiple transactions, or a group of visitors may settle under one bill.
          </p>
        </div>
      </section>

      {/* H. RECENT TRANSACTIONS TABLE */}
      <section className="rounded-xl bg-white border border-slate-200 overflow-hidden">
        <div className="p-5 sm:p-6 border-b border-slate-200 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-base font-semibold text-[#0B3B60]">Recent Transactions</h2>
              <span className="text-[11px] font-medium text-slate-600 bg-slate-100 rounded px-2 py-0.5">
                {filteredTransactions.length} Records
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              Unified feed from POS Terminal 1 and POS Terminal 2
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Search TXN ID or method..."
                value={txnSearch}
                onChange={(e) => setTxnSearch(e.target.value)}
                className="pl-8 pr-3 py-1.5 text-xs rounded-lg border border-slate-200 focus:border-[#0B3B60] outline-none w-48"
              />
            </div>

            <div className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white">
              <SlidersHorizontal className="w-3.5 h-3.5 text-slate-500" />
              <select
                value={posFilter}
                onChange={(e) => setPosFilter(e.target.value as 'ALL' | 'POS 1' | 'POS 2')}
                aria-label="Filter by POS Source"
                className="bg-transparent font-medium text-[#0B3B60] outline-none"
              >
                <option value="ALL">All POS Sources</option>
                <option value="POS 1">POS 1</option>
                <option value="POS 2">POS 2</option>
              </select>
            </div>

            <select
              value={statusFilter}
              onChange={(e) =>
                setStatusFilter(e.target.value as 'ALL' | 'Completed' | 'Pending' | 'Refunded')
              }
              aria-label="Filter by Payment Status"
              className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium bg-white text-[#0B3B60] outline-none"
            >
              <option value="ALL">All Statuses</option>
              <option value="Completed">Completed</option>
              <option value="Pending">Pending</option>
              <option value="Refunded">Refunded</option>
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <th className="py-3 px-5">
                  <button
                    type="button"
                    onClick={() => handleSort('id')}
                    className="inline-flex items-center gap-1 hover:text-[#0B3B60]"
                  >
                    <span>Transaction ID</span>
                    <ArrowDownUp className="w-3 h-3" />
                  </button>
                </th>
                <th className="py-3 px-5">POS Source</th>
                <th className="py-3 px-5">
                  <button
                    type="button"
                    onClick={() => handleSort('timestamp')}
                    className="inline-flex items-center gap-1 hover:text-[#0B3B60]"
                  >
                    <span>Date &amp; Time</span>
                    <ArrowDownUp className="w-3 h-3" />
                  </button>
                </th>
                <th className="py-3 px-5">Method</th>
                <th className="py-3 px-5">
                  <button
                    type="button"
                    onClick={() => handleSort('amount')}
                    className="inline-flex items-center gap-1 hover:text-[#0B3B60]"
                  >
                    <span>Amount</span>
                    <ArrowDownUp className="w-3 h-3" />
                  </button>
                </th>
                <th className="py-3 px-5">Payment Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {filteredTransactions.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-500">
                    No demo transactions match your current filter.
                  </td>
                </tr>
              ) : (
                filteredTransactions.map((txn) => (
                  <tr key={txn.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3.5 px-5 font-mono font-semibold text-[#0B3B60]">
                      {txn.id}
                    </td>
                    <td className="py-3.5 px-5">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium border ${
                          txn.posSource === 'POS 1'
                            ? 'bg-slate-100 text-[#0B3B60] border-slate-200'
                            : 'bg-teal-50 text-[#2E8B57] border-teal-200'
                        }`}
                      >
                        {txn.posSource}
                      </span>
                    </td>
                    <td className="py-3.5 px-5 font-mono text-slate-600">{txn.timestamp}</td>
                    <td className="py-3.5 px-5 text-slate-700">{txn.paymentMethod}</td>
                    <td className="py-3.5 px-5 font-semibold text-[#0B3B60] tabular-nums">
                      {formatINR(txn.amount)}
                    </td>
                    <td className="py-3.5 px-5">
                      <span
                        className={`inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-medium border ${
                          txn.status === 'Completed'
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            : txn.status === 'Pending'
                            ? 'bg-amber-50 text-amber-800 border-amber-200'
                            : 'bg-rose-50 text-rose-700 border-rose-200'
                        }`}
                      >
                        {txn.status}
                      </span>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <DeviceActionModal
        device={modalDevice}
        mode={modalMode}
        onClose={() => {
          setModalDevice(null);
          setModalMode(null);
        }}
      />
    </div>
  );
}
