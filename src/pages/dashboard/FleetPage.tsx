import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Bus,
  Camera,
  CreditCard,
  Layers,
  Navigation,
  Plus,
  RefreshCw,
  Route as RouteIcon,
  ShieldAlert,
  Ticket,
  Trash2,
  UserPlus,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Modal } from '../../components/common/Modal';
import { FleetGpsMap } from '../../components/fleet/FleetGpsMap';
import { fleetApi } from '../../services/fleetApi';

type TabKey = 'overview' | 'gps' | 'buses' | 'crew' | 'routes' | 'intelligence' | 'team';

const TABS: { key: TabKey; label: string; icon: any }[] = [
  { key: 'overview', label: 'Fleet Overview', icon: Activity },
  { key: 'gps', label: 'Live GPS Map', icon: Navigation },
  { key: 'buses', label: 'Buses (150+ Scale)', icon: Bus },
  { key: 'crew', label: 'Drivers & Conductors', icon: Users },
  { key: 'routes', label: 'Routes & Trips', icon: RouteIcon },
  { key: 'intelligence', label: 'AI & Ticketing/POS', icon: Ticket },
  { key: 'team', label: 'Fleet Roles', icon: ShieldAlert },
];

function formatInr(v: number | string | null | undefined) {
  return `₹${Number(v ?? 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;
}

export function FleetPage() {
  const [activeTab, setActiveTab] = useState<TabKey>('overview');
  const [dashboard, setDashboard] = useState<any>(null);
  const [busesList, setBusesList] = useState<{ total: number; max_buses: number; items: any[] } | null>(null);
  const [crewData, setCrewData] = useState<any>(null);
  const [routesData, setRoutesData] = useState<any>(null);
  const [intelData, setIntelData] = useState<any>(null);
  const [ticketingData, setTicketingData] = useState<any>(null);
  const [teamData, setTeamData] = useState<any[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Dashboard filters
  const [busFilter, setBusFilter] = useState('');
  const [routeFilter, setRouteFilter] = useState('');
  const [driverFilter, setDriverFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [dateFilter, setDateFilter] = useState('');

  // GPS map selection & history
  const [selectedBusId, setSelectedBusId] = useState<number | null>(null);
  const [gpsHistory, setGpsHistory] = useState<any[]>([]);

  // Modals
  const [busModal, setBusModal] = useState(false);
  const [bulkModal, setBulkModal] = useState(false);
  const [driverModal, setDriverModal] = useState(false);
  const [conductorModal, setConductorModal] = useState(false);
  const [assignModal, setAssignModal] = useState(false);
  const [routeModal, setRouteModal] = useState(false);
  const [tripModal, setTripModal] = useState(false);
  const [ticketModal, setTicketModal] = useState(false);
  const [teamModal, setTeamModal] = useState(false);

  // Form states
  const [regNum, setRegNum] = useState('');
  const [busName, setBusName] = useState('');
  const [busType, setBusType] = useState('AC Electric City Bus');
  const [seatingCap, setSeatingCap] = useState('45');
  const [busRouteId, setBusRouteId] = useState('');
  const [gpsCode, setGpsCode] = useState('');

  const [bulkCount, setBulkCount] = useState('144');
  const [bulkPrefix, setBulkPrefix] = useState('KA-01-BG-');
  const [bulkStart, setBulkStart] = useState('1101');

  const [drvEmpId, setDrvEmpId] = useState('');
  const [drvName, setDrvName] = useState('');
  const [drvPhone, setDrvPhone] = useState('');
  const [drvLic, setDrvLic] = useState('');

  const [cndEmpId, setCndEmpId] = useState('');
  const [cndName, setCndName] = useState('');
  const [cndPhone, setCndPhone] = useState('');

  const [assignBusId, setAssignBusId] = useState('');
  const [assignDriverId, setAssignDriverId] = useState('');
  const [assignConductorId, setAssignConductorId] = useState('');
  const [assignNotes, setAssignNotes] = useState('');

  const [rtNum, setRtNum] = useState('');
  const [rtOrigin, setRtOrigin] = useState('');
  const [rtDest, setRtDest] = useState('');
  const [rtStopsText, setRtStopsText] = useState('Central Hub, Ring Road Junction, Terminal Bay');

  const [trpRouteId, setTrpRouteId] = useState('');
  const [trpBusId, setTrpBusId] = useState('');
  const [trpDriverId, setTrpDriverId] = useState('');
  const [trpConductorId, setTrpConductorId] = useState('');

  const [tktBusId, setTktBusId] = useState('');
  const [tktAmount, setTktAmount] = useState('450');
  const [tktCount, setTktCount] = useState('10');
  const [tktStatus, setTktStatus] = useState('completed');

  const [tmName, setTmName] = useState('');
  const [tmEmail, setTmEmail] = useState('');
  const [tmPassword, setTmPassword] = useState('');
  const [tmRole, setTmRole] = useState('bus_manager');

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fleetApi.getDashboard({
        bus_number: busFilter || undefined,
        route_id: routeFilter || undefined,
        driver_id: driverFilter || undefined,
        status: statusFilter || undefined,
        date_str: dateFilter || undefined,
      });
      setDashboard(res);
      if (!selectedBusId && res.buses?.length > 0) {
        setSelectedBusId(res.buses[0].id);
      }
      if (!assignBusId && res.buses?.length > 0) setAssignBusId(String(res.buses[0].id));
      if (!trpBusId && res.buses?.length > 0) setTrpBusId(String(res.buses[0].id));
      if (!tktBusId && res.buses?.length > 0) setTktBusId(String(res.buses[0].id));
      if (!trpRouteId && res.routes?.length > 0) setTrpRouteId(String(res.routes[0].id));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load fleet dashboard.');
    } finally {
      setLoading(false);
    }
  }, [busFilter, routeFilter, driverFilter, statusFilter, dateFilter, selectedBusId, assignBusId, trpBusId, tktBusId, trpRouteId]);

  const loadTabDetails = useCallback(async () => {
    try {
      if (activeTab === 'buses') {
        const res = await fleetApi.getBuses(busFilter || undefined, 250, 0);
        setBusesList(res);
      } else if (activeTab === 'crew') {
        const res = await fleetApi.getDriversAndConductors();
        setCrewData(res);
      } else if (activeTab === 'routes') {
        const [rt, cr] = await Promise.all([fleetApi.getRoutesAndTrips(), fleetApi.getDriversAndConductors()]);
        setRoutesData(rt);
        setCrewData(cr);
      } else if (activeTab === 'intelligence') {
        const intl = await fleetApi.getIntelligence();
        setIntelData(intl);
        if (!dashboard?.role_scoped) {
          const tkt = await fleetApi.getTicketing();
          setTicketingData(tkt);
        }
      } else if (activeTab === 'team' && !dashboard?.role_scoped) {
        const tm = await fleetApi.getFleetTeam();
        setTeamData(tm.items);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load fleet details.');
    }
  }, [activeTab, busFilter, dashboard?.role_scoped]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    loadTabDetails();
  }, [loadTabDetails]);

  useEffect(() => {
    if (!selectedBusId || activeTab !== 'gps') return;
    fleetApi
      .getBusGpsHistory(selectedBusId)
      .then((res) => setGpsHistory(res.events))
      .catch(() => setGpsHistory([]));
  }, [selectedBusId, activeTab]);

  const notify = (msg: string) => {
    setNotice(msg);
    setTimeout(() => setNotice(null), 5000);
  };

  const handleRegisterBus = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await fleetApi.registerBus({
        registration_number: regNum,
        bus_name: busName,
        bus_type: busType,
        seating_capacity: Number(seatingCap),
        assigned_route_id: busRouteId ? Number(busRouteId) : null,
        gps_device_code: gpsCode || undefined,
      });
      setBusModal(false);
      setRegNum('');
      setBusName('');
      setGpsCode('');
      notify('Registered new bus into fleet.');
      await Promise.all([loadDashboard(), loadTabDetails()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to register bus.');
    }
  };

  const handleBulkRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await fleetApi.bulkRegisterBuses({
        count: Number(bulkCount),
        registration_prefix: bulkPrefix,
        start_number: Number(bulkStart),
        bus_name_prefix: 'BillGuard Fleet Coach',
        bus_type: 'AC Electric City Bus',
        seating_capacity: 45,
        assigned_route_id: dashboard?.routes?.[0]?.id ?? null,
      });
      setBulkModal(false);
      notify(`Registered ${res.created_count} buses. Total active: ${res.total_buses_now}/${res.max_buses}.`);
      await Promise.all([loadDashboard(), loadTabDetails()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Bulk registration failed.');
    }
  };

  const kpis = dashboard?.kpis;
  const fleetInfo = dashboard?.fleet;
  const selectedBus = dashboard?.buses?.find((b: any) => b.id === selectedBusId) || dashboard?.buses?.[0];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl sm:text-2xl font-bold text-[#0B3B60]">Fleet Management & Bus Intelligence</h1>
          </div>
          <p className="text-sm text-slate-500 mt-1">
            Unified bus registration (150+ buses), live GPS corridor tracking, driver/conductor rosters, AI occupancy, and POS ticketing.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {fleetInfo && (
            <div className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-[#0B3B60]">
              Fleet Capacity: {fleetInfo.registered_buses_total} / {fleetInfo.max_buses} buses
            </div>
          )}
          <button
            type="button"
            onClick={() => {
              loadDashboard();
              loadTabDetails();
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {dashboard?.role_scoped && (
        <div className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs text-sky-900 flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 shrink-0" />
          <span>
            Role-Scoped Crew Access ({dashboard.viewer_role}): showing only buses and trips assigned to your employee profile. Fleet-wide revenue and admin controls are restricted.
          </span>
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-700">
          {notice}
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-2">
        {TABS.filter((t) => !(dashboard?.role_scoped && (t.key === 'team' || t.key === 'crew'))).map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              type="button"
              onClick={() => setActiveTab(tab.key)}
              className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold transition-colors ${
                active ? 'bg-[#0B3B60] text-white' : 'bg-white text-slate-600 border border-slate-200 hover:bg-slate-50'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* OVERVIEW TAB */}
      {activeTab === 'overview' && kpis && (
        <div className="space-y-6">
          {/* Filters Bar */}
          <div className="bg-white rounded-2xl border border-slate-200 p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <input
              type="text"
              value={busFilter}
              onChange={(e) => setBusFilter(e.target.value)}
              placeholder="Filter bus reg / code..."
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs focus:border-[#1A6B8E] focus:outline-none"
            />
            <select
              value={routeFilter}
              onChange={(e) => setRouteFilter(e.target.value)}
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs bg-white"
            >
              <option value="">All Routes</option>
              {dashboard.routes.map((r: any) => (
                <option key={r.id} value={r.id}>
                  {r.route_number}: {r.origin} → {r.destination}
                </option>
              ))}
            </select>
            {!dashboard.role_scoped && (
              <select
                value={driverFilter}
                onChange={(e) => setDriverFilter(e.target.value)}
                className="rounded-lg border border-slate-200 px-3 py-2 text-xs bg-white"
              >
                <option value="">All Drivers</option>
                {dashboard.drivers.map((d: any) => (
                  <option key={d.id} value={d.id}>
                    {d.full_name} ({d.employee_id})
                  </option>
                ))}
              </select>
            )}
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs bg-white"
            >
              <option value="">All Movement States</option>
              <option value="running">Running</option>
              <option value="stopped">Stopped</option>
              <option value="offline">Offline</option>
            </select>
            <input
              type="date"
              value={dateFilter}
              onChange={(e) => setDateFilter(e.target.value)}
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs"
            />
          </div>

          {/* KPI Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard title="Total Buses" value={String(kpis.total_buses)} sub={`${fleetInfo.remaining_bus_slots} slots free (limit ${fleetInfo.max_buses})`} />
            <StatCard title="Running / Stopped / Offline" value={`${kpis.running_buses} / ${kpis.stopped_buses} / ${kpis.offline_buses}`} sub={`${kpis.active_trips} active trips running`} />
            <StatCard title="Passengers & Occupancy" value={`${kpis.total_passengers} / ${kpis.current_fleet_occupancy}`} sub="Boardings vs onboard now (crew excluded)" />
            <StatCard
              title="Ticket Revenue & GPS"
              value={dashboard.role_scoped ? `${kpis.gps_live_count} Live GPS` : formatInr(kpis.total_ticket_revenue_inr)}
              sub={`GPS: ${kpis.gps_live_count} live, ${kpis.gps_stale_or_missing_count} stale/missing`}
            />
          </div>

          {/* Revenue Charts */}
          {!dashboard.role_scoped && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
                <h3 className="text-sm font-bold text-[#0B3B60] mb-3">Ticket Revenue by Bus (INR)</h3>
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={dashboard.revenue_by_bus}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="bus_label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(v: any) => formatInr(Number(v))} />
                      <Bar dataKey="revenue_inr" fill="#0B3B60" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
              <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
                <h3 className="text-sm font-bold text-[#0B3B60] mb-3">Ticket Revenue by Route (INR)</h3>
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={dashboard.revenue_by_route}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="route_label" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(v: any) => formatInr(Number(v))} />
                      <Bar dataKey="revenue_inr" fill="#1A6B8E" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}

          {/* Fleet Operations Table */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                  <th className="py-3 px-4">Bus</th>
                  <th className="py-3 px-4">Route</th>
                  <th className="py-3 px-4">Crew (Driver / Conductor)</th>
                  <th className="py-3 px-4">GPS & Status</th>
                  <th className="py-3 px-4">AI Occupancy</th>
                  <th className="py-3 px-4">Camera / POS</th>
                  {!dashboard.role_scoped && <th className="py-3 px-4">Revenue</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {dashboard.buses.length === 0 ? (
                  <tr>
                    <td colSpan={dashboard.role_scoped ? 6 : 7} className="py-10 px-4 text-center text-slate-500">
                      No buses registered yet. Open the <strong className="text-[#0B3B60]">Buses (150+ Scale)</strong> tab to register your first bus.
                    </td>
                  </tr>
                ) : (
                  dashboard.buses.slice(0, 50).map((b: any) => (
                  <tr key={b.id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-4">
                      <div className="font-bold text-[#0B3B60]">{b.registration_number}</div>
                      <div className="text-slate-500">{b.bus_name} ({b.bus_code})</div>
                    </td>
                    <td className="py-3 px-4 text-slate-700">{b.route_label}</td>
                    <td className="py-3 px-4">
                      <div className="text-slate-800 font-medium">{b.driver_name}</div>
                      <div className="text-slate-500">Cond: {b.conductor_name}</div>
                    </td>
                    <td className="py-3 px-4">
                      <span
                        className={`inline-block px-2 py-0.5 rounded-full font-semibold ${
                          b.tracking_status === 'running'
                            ? 'bg-emerald-50 text-emerald-700'
                            : b.tracking_status === 'stopped'
                            ? 'bg-amber-50 text-amber-700'
                            : 'bg-rose-50 text-rose-700'
                        }`}
                      >
                        {b.tracking_status} {b.speed_kmph ? `• ${b.speed_kmph} km/h` : ''}
                      </span>
                      <div className="text-[11px] text-slate-500 mt-0.5">{b.gps_health}</div>
                    </td>
                    <td className="py-3 px-4 font-semibold text-[#0B3B60]">
                      {b.current_occupancy} / {b.seating_capacity}
                      <div className="text-[10px] font-normal text-slate-500">{b.driver_conductor_count} crew excluded</div>
                    </td>
                    <td className="py-3 px-4 text-[11px] text-slate-600">
                      <div>Cam: {b.camera_status}</div>
                      <div>POS: {b.pos_status}</div>
                    </td>
                    {!dashboard.role_scoped && (
                      <td className="py-3 px-4 font-semibold text-emerald-700">{formatInr(b.revenue_inr)}</td>
                    )}
                  </tr>
                ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* LIVE GPS TAB */}
      {activeTab === 'gps' && dashboard && (
        <div className="space-y-6">
          <FleetGpsMap
            buses={dashboard.buses}
            routes={dashboard.routes}
            selectedBusId={selectedBusId}
            onSelectBus={setSelectedBusId}
          />

          {selectedBus && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-[#0B3B60]">
                    Selected Bus Telemetry: {selectedBus.registration_number}
                  </h3>
                </div>
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg bg-slate-50 p-3">
                    <div className="text-slate-500">GPS Signal Status</div>
                    <div className="font-bold text-[#0B3B60] mt-0.5">{selectedBus.gps_health}</div>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-3">
                    <div className="text-slate-500">Source Type</div>
                    <div className="font-bold text-[#0B3B60] mt-0.5">{selectedBus.gps_source_type || 'No Signal Yet'}</div>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-3">
                    <div className="text-slate-500">Latitude / Longitude</div>
                    <div className="font-bold text-[#0B3B60] mt-0.5">
                      {typeof selectedBus.latitude === 'number'
                        ? `${selectedBus.latitude.toFixed(5)}, ${selectedBus.longitude.toFixed(5)}`
                        : 'Unavailable'}
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-3">
                    <div className="text-slate-500">Speed</div>
                    <div className="font-bold text-[#0B3B60] mt-0.5">
                      {selectedBus.speed_kmph !== null && selectedBus.speed_kmph !== undefined
                        ? `${selectedBus.speed_kmph} km/h`
                        : '—'}
                    </div>
                  </div>
                </div>
              </div>

              <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
                <h3 className="text-sm font-bold text-[#0B3B60] mb-3">Route GPS History</h3>
                <div className="space-y-2 max-h-56 overflow-y-auto text-xs">
                  {gpsHistory.length === 0 ? (
                    <p className="text-slate-500">No GPS events recorded for this bus yet.</p>
                  ) : (
                    gpsHistory.map((ev) => (
                      <div key={ev.id} className="flex items-center justify-between border border-slate-100 rounded-lg px-3 py-2">
                        <div>
                          <span className="font-semibold text-[#0B3B60]">
                            {ev.latitude.toFixed(4)}, {ev.longitude.toFixed(4)}
                          </span>{' '}
                          <span className="text-slate-500">({ev.source_type})</span>
                        </div>
                        <div className="text-slate-500">
                          {ev.speed_kmph ?? 0} km/h • {new Date(ev.recorded_at).toLocaleTimeString()}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* BUSES REGISTRY (150+ SCALE) TAB */}
      {activeTab === 'buses' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <input
              type="text"
              value={busFilter}
              onChange={(e) => setBusFilter(e.target.value)}
              placeholder="Search registration number, code, or fleet name..."
              className="w-full sm:w-80 rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white"
            />
            {!dashboard?.role_scoped && (
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setBulkModal(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-[#0B3B60] px-3.5 py-2 text-xs font-semibold"
                >
                  <Layers className="w-4 h-4" />
                  Bulk Register (150+ Fleet)
                </button>
                <button
                  type="button"
                  onClick={() => setBusModal(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B60] hover:bg-[#134E7A] text-white px-3.5 py-2 text-xs font-semibold"
                >
                  <Plus className="w-4 h-4" />
                  Register Bus
                </button>
              </div>
            )}
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
            <div className="px-4 py-3 border-b border-slate-100 text-xs text-slate-500 flex justify-between">
              <span>Showing {busesList?.items.length ?? 0} of {busesList?.total ?? 0} registered buses</span>
              <span>Account Limit: {busesList?.max_buses ?? 150} buses</span>
            </div>
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                  <th className="py-3 px-4">Internal ID & Reg No.</th>
                  <th className="py-3 px-4">Name & Type</th>
                  <th className="py-3 px-4">Seats / Route</th>
                  <th className="py-3 px-4">Linked Hardware IDs</th>
                  <th className="py-3 px-4">Status</th>
                  {!dashboard?.role_scoped && <th className="py-3 px-4 text-right">Actions</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {(busesList?.items || []).map((b) => (
                  <tr key={b.id}>
                    <td className="py-3 px-4">
                      <div className="font-bold text-[#0B3B60]">{b.registration_number}</div>
                      <div className="text-slate-500">{b.bus_code}</div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="font-medium text-slate-800">{b.bus_name}</div>
                      <div className="text-slate-500">{b.bus_type}</div>
                    </td>
                    <td className="py-3 px-4 text-slate-700">
                      {b.seating_capacity} seats • {b.route_number || 'Unassigned'}
                    </td>
                    <td className="py-3 px-4 text-[11px] text-slate-500">
                      <div>GPS: {b.gps_device_code || 'Unlinked'}</div>
                      <div>Cam: {b.camera_device_code || 'Unlinked'}</div>
                    </td>
                    <td className="py-3 px-4 capitalize font-semibold text-[#0B3B60]">{b.operational_status}</td>
                    {!dashboard?.role_scoped && (
                      <td className="py-3 px-4 text-right space-x-2">
                        <button
                          type="button"
                          onClick={async () => {
                            await fleetApi.updateBus(b.id, {
                              operational_status: b.operational_status === 'active' ? 'deactivated' : 'active',
                            });
                            await Promise.all([loadDashboard(), loadTabDetails()]);
                          }}
                          className="rounded border border-slate-200 px-2 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          {b.operational_status === 'active' ? 'Deactivate' : 'Activate'}
                        </button>
                        <button
                          type="button"
                          onClick={async () => {
                            await fleetApi.deleteBus(b.id);
                            await Promise.all([loadDashboard(), loadTabDetails()]);
                          }}
                          className="rounded border border-rose-200 p-1 text-rose-600 hover:bg-rose-50 inline-flex align-middle"
                          title="Remove bus"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* DRIVERS & CONDUCTORS TAB */}
      {activeTab === 'crew' && crewData && (
        <div className="space-y-6">
          <div className="flex flex-wrap justify-end gap-2">
            <button
              type="button"
              onClick={() => setDriverModal(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-[#0B3B60]"
            >
              <Plus className="w-3.5 h-3.5" />
              Register Driver
            </button>
            <button
              type="button"
              onClick={() => setConductorModal(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-[#0B3B60]"
            >
              <Plus className="w-3.5 h-3.5" />
              Register Conductor
            </button>
            <button
              type="button"
              onClick={() => setAssignModal(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B60] text-white px-3.5 py-2 text-xs font-semibold"
            >
              Assign Crew to Bus / Trip
            </button>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
              <h3 className="text-sm font-bold text-[#0B3B60] mb-3">Drivers ({crewData.drivers.length})</h3>
              <div className="space-y-2.5 text-xs">
                {crewData.drivers.map((d: any) => (
                  <div key={d.id} className="rounded-xl border border-slate-100 p-3 flex justify-between">
                    <div>
                      <div className="font-bold text-[#0B3B60]">{d.full_name} ({d.employee_id})</div>
                      <div className="text-slate-500">Licence: {d.license_number} • {d.contact_number}</div>
                    </div>
                    <span className="text-emerald-700 font-semibold capitalize">{d.status}</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
              <h3 className="text-sm font-bold text-[#0B3B60] mb-3">Conductors ({crewData.conductors.length})</h3>
              <div className="space-y-2.5 text-xs">
                {crewData.conductors.map((c: any) => (
                  <div key={c.id} className="rounded-xl border border-slate-100 p-3 flex justify-between">
                    <div>
                      <div className="font-bold text-[#0B3B60]">{c.full_name} ({c.employee_id})</div>
                      <div className="text-slate-500">Badge: {c.badge_number || 'N/A'} • {c.contact_number}</div>
                    </div>
                    <span className="text-emerald-700 font-semibold capitalize">{c.status}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm overflow-x-auto">
            <h3 className="text-sm font-bold text-[#0B3B60] mb-3">Assignment Audit History (Dynamic Shifts)</h3>
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 uppercase text-[11px]">
                  <th className="py-2 px-3">Role</th>
                  <th className="py-2 px-3">Staff</th>
                  <th className="py-2 px-3">Bus</th>
                  <th className="py-2 px-3">Shift State</th>
                  <th className="py-2 px-3">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {crewData.assignment_history.map((h: any) => (
                  <tr key={h.id}>
                    <td className="py-2.5 px-3 font-semibold text-[#0B3B60]">{h.role}</td>
                    <td className="py-2.5 px-3">{h.person_name}</td>
                    <td className="py-2.5 px-3 font-medium">{h.bus_registration}</td>
                    <td className="py-2.5 px-3">
                      <span className={`px-2 py-0.5 rounded-full font-semibold ${h.is_current ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}`}>
                        {h.is_current ? 'Active Assignment' : 'Completed Shift'}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-slate-500">{h.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ROUTES & TRIPS TAB */}
      {activeTab === 'routes' && routesData && (
        <div className="space-y-6">
          {!dashboard?.role_scoped && (
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setRouteModal(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-[#0B3B60]"
              >
                <Plus className="w-3.5 h-3.5" />
                Create Route
              </button>
              <button
                type="button"
                onClick={() => setTripModal(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B60] text-white px-3.5 py-2 text-xs font-semibold"
              >
                <Plus className="w-3.5 h-3.5" />
                Schedule Trip
              </button>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {routesData.routes.map((r: any) => (
              <div key={r.id} className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#1A6B8E]">{r.route_number}</span>
                  <span className="text-[11px] text-slate-500">{r.distance_km} km • {r.planned_duration_min}m</span>
                </div>
                <div className="font-bold text-sm text-[#0B3B60] mt-1">{r.origin} → {r.destination}</div>
                <div className="mt-3 space-y-1 text-xs text-slate-600">
                  {r.stops.map((s: any) => (
                    <div key={s.id} className="flex justify-between">
                      <span>{s.stop_order}. {s.stop_name}</span>
                      <span className="text-slate-400">+{s.eta_offset_min}m</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm overflow-x-auto">
            <h3 className="text-sm font-bold text-[#0B3B60] mb-3">Trip Schedule & History</h3>
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 uppercase text-[11px]">
                  <th className="py-2 px-3">Trip</th>
                  <th className="py-2 px-3">Route & Bus</th>
                  <th className="py-2 px-3">Driver / Conductor</th>
                  <th className="py-2 px-3">Planned Departure</th>
                  <th className="py-2 px-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {routesData.trips.map((t: any) => (
                  <tr key={t.id}>
                    <td className="py-2.5 px-3 font-bold text-[#0B3B60]">{t.trip_code}</td>
                    <td className="py-2.5 px-3">{t.route_number} • {t.bus_registration}</td>
                    <td className="py-2.5 px-3">{t.driver_name} / {t.conductor_name}</td>
                    <td className="py-2.5 px-3 text-slate-500">{new Date(t.planned_departure).toLocaleString()}</td>
                    <td className="py-2.5 px-3">
                      <select
                        disabled={dashboard?.role_scoped}
                        value={t.status}
                        onChange={async (e) => {
                          await fleetApi.updateTripStatus(t.id, e.target.value);
                          await Promise.all([loadDashboard(), loadTabDetails()]);
                        }}
                        className="rounded border border-slate-200 px-2 py-1 text-xs bg-white capitalize"
                      >
                        <option value="scheduled">Scheduled</option>
                        <option value="running">Running</option>
                        <option value="completed">Completed</option>
                        <option value="cancelled">Cancelled</option>
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* AI INTELLIGENCE & TICKETING/POS TAB */}
      {activeTab === 'intelligence' && intelData && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard title="Total Boardings" value={String(intelData.summary.total_passenger_boardings)} sub="Passengers detected by AI cameras" />
            <StatCard title="Current Occupancy" value={String(intelData.summary.current_passenger_occupancy)} sub="Boardings minus alightings" />
            <StatCard title="Driver & Conductor Excluded" value={String(intelData.summary.classified_crew_excluded)} sub="0 contribution to passenger counts" />
            <StatCard title="Unique Passengers Est." value={String(intelData.summary.unique_passengers_estimate)} sub="Privacy-safe pseudonymous tracking" />
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm overflow-x-auto">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2">
                <Camera className="w-4 h-4 text-[#1A6B8E]" />
                <h3 className="text-sm font-bold text-[#0B3B60]">Bus AI Camera Occupancy (Passengers Separated from Crew)</h3>
              </div>
            </div>
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500 uppercase text-[11px]">
                  <th className="py-2 px-3">Bus</th>
                  <th className="py-2 px-3">Camera Status</th>
                  <th className="py-2 px-3">Boardings / Alightings</th>
                  <th className="py-2 px-3">Onboard Occupancy</th>
                  <th className="py-2 px-3">Excluded Crew</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {intelData.buses.map((b: any) => (
                  <tr key={b.bus_id}>
                    <td className="py-2.5 px-3 font-bold text-[#0B3B60]">{b.registration_number}</td>
                    <td className="py-2.5 px-3">{b.camera_code} • {b.camera_status}</td>
                    <td className="py-2.5 px-3">{b.total_boardings} in / {b.total_alightings} out</td>
                    <td className="py-2.5 px-3 font-semibold">{b.current_occupancy} / {b.seating_capacity}</td>
                    <td className="py-2.5 px-3 text-emerald-700 font-semibold">{b.driver_conductor_count} staff (0 pax count)</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {!dashboard?.role_scoped && ticketingData && (
            <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm overflow-x-auto">
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                  <CreditCard className="w-4 h-4 text-[#1A6B8E]" />
                  <h3 className="text-sm font-bold text-[#0B3B60]">
                    Bus POS & Ticketing Revenue (Net {formatInr(ticketingData.summary.total_net_revenue_inr)} • {ticketingData.summary.total_tickets_issued} tickets)
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => setTicketModal(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B60] text-white px-3 py-1.5 text-xs font-semibold"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Log Ticket / Refund
                </button>
              </div>
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 uppercase text-[11px]">
                    <th className="py-2 px-3">Ticket Ref</th>
                    <th className="py-2 px-3">Bus & Route</th>
                    <th className="py-2 px-3">Tickets</th>
                    <th className="py-2 px-3">Gross / Refund / Net</th>
                    <th className="py-2 px-3">Method & Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {ticketingData.transactions.map((tx: any) => (
                    <tr key={tx.id}>
                      <td className="py-2.5 px-3 font-bold text-[#0B3B60]">{tx.ticket_ref}</td>
                      <td className="py-2.5 px-3">{tx.bus_registration} • {tx.route_number || '—'}</td>
                      <td className="py-2.5 px-3">{tx.ticket_count}</td>
                      <td className="py-2.5 px-3 font-semibold">
                        {formatInr(tx.gross_amount_inr)} / -{formatInr(tx.refund_amount_inr)} /{' '}
                        <span className="text-emerald-700">{formatInr(tx.net_amount_inr)}</span>
                      </td>
                      <td className="py-2.5 px-3 capitalize">{tx.payment_method} • {tx.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* FLEET TEAM ROLES TAB */}
      {activeTab === 'team' && !dashboard?.role_scoped && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs text-slate-600">
              Create role-scoped accounts for bus managers, route managers, drivers, and conductors.
            </div>
            <button
              type="button"
              onClick={() => setTeamModal(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B60] text-white px-3.5 py-2 text-xs font-semibold"
            >
              <UserPlus className="w-4 h-4" />
              Create Fleet Role Account
            </button>
          </div>
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 uppercase text-[11px] text-slate-500">
                  <th className="py-3 px-4">Name</th>
                  <th className="py-3 px-4">Email</th>
                  <th className="py-3 px-4">Role</th>
                  <th className="py-3 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {teamData.map((m) => (
                  <tr key={m.member_id}>
                    <td className="py-3 px-4 font-bold text-[#0B3B60]">{m.full_name}</td>
                    <td className="py-3 px-4 text-slate-600">{m.email}</td>
                    <td className="py-3 px-4 font-mono text-[#1A6B8E]">{m.role}</td>
                    <td className="py-3 px-4 text-emerald-700 font-semibold">{m.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* MODALS */}
      <Modal open={busModal} onClose={() => setBusModal(false)} title="Register New Bus">
        <form onSubmit={handleRegisterBus} className="space-y-3.5">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Registration Number</label>
              <input type="text" required value={regNum} onChange={(e) => setRegNum(e.target.value)} placeholder="KA-01-BG-2001" className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Seating Capacity</label>
              <input type="number" required min="8" max="120" value={seatingCap} onChange={(e) => setSeatingCap(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Bus / Fleet Name</label>
            <input type="text" required value={busName} onChange={(e) => setBusName(e.target.value)} placeholder="City Metro Coach 10" className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Bus Type</label>
              <input type="text" required value={busType} onChange={(e) => setBusType(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Assigned Route</label>
              <select value={busRouteId} onChange={(e) => setBusRouteId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
                <option value="">Unassigned</option>
                {(dashboard?.routes || []).map((r: any) => <option key={r.id} value={r.id}>{r.route_number}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">GPS Device ID (Optional)</label>
            <input type="text" value={gpsCode} onChange={(e) => setGpsCode(e.target.value)} placeholder="GPS-EXT-01" className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setBusModal(false)} className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-semibold">Cancel</button>
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Save Bus</button>
          </div>
        </form>
      </Modal>

      <Modal open={bulkModal} onClose={() => setBulkModal(false)} title="Bulk Register Buses (Scale up to 150+)">
        <form onSubmit={handleBulkRegister} className="space-y-3.5">
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Count</label>
              <input type="number" required min="1" max="200" value={bulkCount} onChange={(e) => setBulkCount(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Reg Prefix</label>
              <input type="text" required value={bulkPrefix} onChange={(e) => setBulkPrefix(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Start No.</label>
              <input type="number" required value={bulkStart} onChange={(e) => setBulkStart(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setBulkModal(false)} className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-semibold">Cancel</button>
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Batch Register</button>
          </div>
        </form>
      </Modal>

      <Modal open={driverModal} onClose={() => setDriverModal(false)} title="Register Driver">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await fleetApi.registerDriver({
              employee_id: drvEmpId,
              full_name: drvName,
              contact_number: drvPhone,
              license_number: drvLic,
            });
            setDriverModal(false);
            await Promise.all([loadDashboard(), loadTabDetails()]);
          }}
          className="space-y-3"
        >
          <input type="text" required placeholder="Employee ID (e.g. DRV-099)" value={drvEmpId} onChange={(e) => setDrvEmpId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <input type="text" required placeholder="Driver Full Name" value={drvName} onChange={(e) => setDrvName(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <input type="text" required placeholder="Contact Number" value={drvPhone} onChange={(e) => setDrvPhone(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <input type="text" required placeholder="Driving Licence Number" value={drvLic} onChange={(e) => setDrvLic(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <div className="flex justify-end gap-2 pt-2">
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Register Driver</button>
          </div>
        </form>
      </Modal>

      <Modal open={conductorModal} onClose={() => setConductorModal(false)} title="Register Conductor">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await fleetApi.registerConductor({
              employee_id: cndEmpId,
              full_name: cndName,
              contact_number: cndPhone,
            });
            setConductorModal(false);
            await Promise.all([loadDashboard(), loadTabDetails()]);
          }}
          className="space-y-3"
        >
          <input type="text" required placeholder="Employee ID (e.g. CND-099)" value={cndEmpId} onChange={(e) => setCndEmpId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <input type="text" required placeholder="Conductor Full Name" value={cndName} onChange={(e) => setCndName(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <input type="text" required placeholder="Contact Number" value={cndPhone} onChange={(e) => setCndPhone(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <div className="flex justify-end gap-2 pt-2">
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Register Conductor</button>
          </div>
        </form>
      </Modal>

      <Modal open={assignModal} onClose={() => setAssignModal(false)} title="Assign Driver & Conductor to Bus">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await fleetApi.assignCrew({
              bus_id: Number(assignBusId),
              driver_id: assignDriverId ? Number(assignDriverId) : null,
              conductor_id: assignConductorId ? Number(assignConductorId) : null,
              notes: assignNotes || undefined,
            });
            setAssignModal(false);
            await Promise.all([loadDashboard(), loadTabDetails()]);
          }}
          className="space-y-3"
        >
          <select value={assignBusId} onChange={(e) => setAssignBusId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
            {(dashboard?.buses || []).map((b: any) => <option key={b.id} value={b.id}>{b.registration_number} ({b.bus_name})</option>)}
          </select>
          <select value={assignDriverId} onChange={(e) => setAssignDriverId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
            <option value="">No driver change</option>
            {(crewData?.drivers || []).map((d: any) => <option key={d.id} value={d.id}>{d.full_name} ({d.employee_id})</option>)}
          </select>
          <select value={assignConductorId} onChange={(e) => setAssignConductorId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
            <option value="">No conductor change</option>
            {(crewData?.conductors || []).map((c: any) => <option key={c.id} value={c.id}>{c.full_name} ({c.employee_id})</option>)}
          </select>
          <input type="text" placeholder="Shift notes" value={assignNotes} onChange={(e) => setAssignNotes(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <div className="flex justify-end gap-2 pt-2">
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Save Shift Assignment</button>
          </div>
        </form>
      </Modal>

      <Modal open={routeModal} onClose={() => setRouteModal(false)} title="Create Route">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const stops = rtStopsText
              .split(',')
              .map((s) => s.trim())
              .filter(Boolean)
              .map((name, idx) => ({ stop_order: idx + 1, stop_name: name, eta_offset_min: idx * 20 }));
            await fleetApi.createRoute({
              route_number: rtNum,
              origin: rtOrigin,
              destination: rtDest,
              stops,
            });
            setRouteModal(false);
            await Promise.all([loadDashboard(), loadTabDetails()]);
          }}
          className="space-y-3"
        >
          <input type="text" required placeholder="Route Number (e.g. R-405)" value={rtNum} onChange={(e) => setRtNum(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <input type="text" required placeholder="Starting Point" value={rtOrigin} onChange={(e) => setRtOrigin(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <input type="text" required placeholder="Destination" value={rtDest} onChange={(e) => setRtDest(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <input type="text" required placeholder="Comma-separated stops" value={rtStopsText} onChange={(e) => setRtStopsText(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <div className="flex justify-end gap-2 pt-2">
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Create Route</button>
          </div>
        </form>
      </Modal>

      <Modal open={tripModal} onClose={() => setTripModal(false)} title="Schedule Bus Trip">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const now = new Date();
            const later = new Date(now.getTime() + 60 * 60 * 1000);
            await fleetApi.createTrip({
              route_id: Number(trpRouteId),
              bus_id: Number(trpBusId),
              driver_id: trpDriverId ? Number(trpDriverId) : null,
              conductor_id: trpConductorId ? Number(trpConductorId) : null,
              planned_departure: now.toISOString(),
              planned_arrival: later.toISOString(),
            });
            setTripModal(false);
            await Promise.all([loadDashboard(), loadTabDetails()]);
          }}
          className="space-y-3"
        >
          <select value={trpRouteId} onChange={(e) => setTrpRouteId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
            {(routesData?.routes || []).map((r: any) => <option key={r.id} value={r.id}>{r.route_number}: {r.origin} → {r.destination}</option>)}
          </select>
          <select value={trpBusId} onChange={(e) => setTrpBusId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
            {(dashboard?.buses || []).map((b: any) => <option key={b.id} value={b.id}>{b.registration_number}</option>)}
          </select>
          <select value={trpDriverId} onChange={(e) => setTrpDriverId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
            <option value="">Select Driver</option>
            {(crewData?.drivers || []).map((d: any) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
          </select>
          <select value={trpConductorId} onChange={(e) => setTrpConductorId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
            <option value="">Select Conductor</option>
            {(crewData?.conductors || []).map((c: any) => <option key={c.id} value={c.id}>{c.full_name}</option>)}
          </select>
          <div className="flex justify-end gap-2 pt-2">
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Schedule Trip</button>
          </div>
        </form>
      </Modal>

      <Modal open={ticketModal} onClose={() => setTicketModal(false)} title="Log Bus Ticket Sale / Refund">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await fleetApi.recordTicketTx({
              bus_id: Number(tktBusId),
              gross_amount_inr: Number(tktAmount),
              refund_amount_inr: tktStatus === 'refunded' ? Number(tktAmount) : 0,
              ticket_count: Number(tktCount),
              status: tktStatus,
              payment_method: 'UPI / ETM',
            });
            setTicketModal(false);
            await Promise.all([loadDashboard(), loadTabDetails()]);
          }}
          className="space-y-3"
        >
          <select value={tktBusId} onChange={(e) => setTktBusId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
            {(dashboard?.buses || []).map((b: any) => <option key={b.id} value={b.id}>{b.registration_number}</option>)}
          </select>
          <input type="number" required min="1" placeholder="Gross Amount (INR)" value={tktAmount} onChange={(e) => setTktAmount(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <input type="number" required min="1" placeholder="Ticket Count" value={tktCount} onChange={(e) => setTktCount(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <select value={tktStatus} onChange={(e) => setTktStatus(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
            <option value="completed">Completed Sale</option>
            <option value="refunded">Refunded</option>
            <option value="cancelled">Cancelled</option>
          </select>
          <div className="flex justify-end gap-2 pt-2">
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Record Transaction</button>
          </div>
        </form>
      </Modal>

      <Modal open={teamModal} onClose={() => setTeamModal(false)} title="Create Fleet Role Account">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await fleetApi.createFleetTeamMember({
              full_name: tmName,
              email: tmEmail,
              password: tmPassword,
              role: tmRole,
            });
            setTeamModal(false);
            setTmName('');
            setTmEmail('');
            setTmPassword('');
            await loadTabDetails();
          }}
          className="space-y-3"
        >
          <input type="text" required placeholder="Full Name" value={tmName} onChange={(e) => setTmName(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <input type="email" required placeholder="Email Address" value={tmEmail} onChange={(e) => setTmEmail(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <input type="password" required minLength={8} placeholder="Password (min 8 chars)" value={tmPassword} onChange={(e) => setTmPassword(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          <select value={tmRole} onChange={(e) => setTmRole(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
            <option value="fleet_admin">Fleet Admin</option>
            <option value="route_manager">Route Manager</option>
            <option value="bus_manager">Bus Manager</option>
            <option value="driver">Driver (Scoped to Assigned Work)</option>
            <option value="conductor">Conductor (Scoped to Assigned Work)</option>
            <option value="viewer">Viewer</option>
          </select>
          <div className="flex justify-end gap-2 pt-2">
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Create Account</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

function StatCard({ title, value, sub }: { title: string; value: string; sub: string }) {
  return (
    <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
      <div className="text-xs font-semibold text-slate-500">{title}</div>
      <div className="mt-2 text-xl font-bold text-[#0B3B60]">{value}</div>
      <div className="mt-1 text-[11px] text-slate-500">{sub}</div>
    </div>
  );
}
