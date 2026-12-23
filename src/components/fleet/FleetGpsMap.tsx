import React, { useMemo } from 'react';
import { Bus, MapPin, Navigation, Radio } from 'lucide-react';

interface FleetGpsMapProps {
  buses: any[];
  routes: any[];
  selectedBusId: number | null;
  onSelectBus: (busId: number) => void;
}

const ROUTE_COLORS = ['#0B3B60', '#1A6B8E', '#2E8B57', '#D97706'];

export const FleetGpsMap: React.FC<FleetGpsMapProps> = ({
  buses,
  routes,
  selectedBusId,
  onSelectBus,
}) => {
  const positionedBuses = useMemo(
    () => buses.filter((b) => typeof b.latitude === 'number' && typeof b.longitude === 'number'),
    [buses]
  );

  const bounds = useMemo(() => {
    const lats: number[] = [];
    const lngs: number[] = [];
    positionedBuses.forEach((b) => {
      lats.push(b.latitude);
      lngs.push(b.longitude);
    });
    routes.forEach((r) => {
      (r.stops || []).forEach((s: any) => {
        if (typeof s.latitude === 'number' && typeof s.longitude === 'number') {
          lats.push(s.latitude);
          lngs.push(s.longitude);
        }
      });
    });
    if (lats.length === 0) {
      return { minLat: 12.82, maxLat: 13.22, minLng: 77.52, maxLng: 77.76 };
    }
    const minLat = Math.min(...lats) - 0.025;
    const maxLat = Math.max(...lats) + 0.025;
    const minLng = Math.min(...lngs) - 0.025;
    const maxLng = Math.max(...lngs) + 0.025;
    return {
      minLat,
      maxLat: maxLat === minLat ? minLat + 0.05 : maxLat,
      minLng,
      maxLng: maxLng === minLng ? minLng + 0.05 : maxLng,
    };
  }, [positionedBuses, routes]);

  const toXY = (lat: number, lng: number) => {
    const x = ((lng - bounds.minLng) / (bounds.maxLng - bounds.minLng)) * 760 + 40;
    const y = (1 - (lat - bounds.minLat) / (bounds.maxLat - bounds.minLat)) * 360 + 40;
    return { x, y };
  };

  const missingGpsBuses = buses.filter((b) => typeof b.latitude !== 'number' || typeof b.longitude !== 'number');

  return (
    <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-base font-bold text-[#0B3B60]">Interactive Fleet Corridor & Live GPS Map</h3>
          </div>
          <p className="text-xs text-slate-500 mt-0.5">
            Coordinates come strictly from GPS devices / authorized driver mobile apps (AI cameras do not provide GPS).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <span className="inline-flex items-center gap-1.5 text-emerald-700 font-medium">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-500" /> Running
          </span>
          <span className="inline-flex items-center gap-1.5 text-amber-700 font-medium">
            <span className="w-2.5 h-2.5 rounded-full bg-amber-500" /> Stopped
          </span>
          <span className="inline-flex items-center gap-1.5 text-rose-700 font-medium">
            <span className="w-2.5 h-2.5 rounded-full bg-rose-500" /> Stale / Offline
          </span>
        </div>
      </div>

      <div className="relative rounded-xl border border-slate-200 bg-slate-50 overflow-hidden">
        <svg viewBox="0 0 840 440" className="w-full h-[340px] sm:h-[400px] block">
          {/* Subtle coordinate grid */}
          <defs>
            <pattern id="fleetGrid" width="60" height="60" patternUnits="userSpaceOnUse">
              <path d="M 60 0 L 0 0 0 60" fill="none" stroke="#E2E8F0" strokeWidth="1" />
            </pattern>
          </defs>
          <rect width="840" height="440" fill="url(#fleetGrid)" />

          {/* Route polylines and stops */}
          {routes.map((route, rIdx) => {
            const validStops = (route.stops || []).filter(
              (s: any) => typeof s.latitude === 'number' && typeof s.longitude === 'number'
            );
            if (validStops.length < 2) return null;
            const points = validStops
              .map((s: any) => {
                const pt = toXY(s.latitude, s.longitude);
                return `${pt.x},${pt.y}`;
              })
              .join(' ');
            const color = ROUTE_COLORS[rIdx % ROUTE_COLORS.length];
            return (
              <g key={route.id}>
                <polyline
                  fill="none"
                  stroke={color}
                  strokeWidth="3"
                  strokeDasharray="6 4"
                  strokeOpacity="0.65"
                  points={points}
                />
                {validStops.map((s: any) => {
                  const pt = toXY(s.latitude, s.longitude);
                  return (
                    <g key={`${route.id}-${s.stop_order}`}>
                      <circle cx={pt.x} cy={pt.y} r="4.5" fill="#ffffff" stroke={color} strokeWidth="2" />
                      <text
                        x={pt.x + 8}
                        y={pt.y + 3}
                        fontSize="10"
                        fill="#475569"
                        fontWeight="500"
                      >
                        {s.stop_name}
                      </text>
                    </g>
                  );
                })}
              </g>
            );
          })}

          {/* Bus markers */}
          {positionedBuses.map((bus) => {
            const pt = toXY(bus.latitude, bus.longitude);
            const isSelected = bus.bus_id === selectedBusId || bus.id === selectedBusId;
            const bid = bus.bus_id ?? bus.id;
            const markerColor =
              bus.tracking_status === 'running'
                ? '#10B981'
                : bus.tracking_status === 'stopped'
                ? '#F59E0B'
                : '#EF4444';

            return (
              <g
                key={bid}
                transform={`translate(${pt.x}, ${pt.y})`}
                onClick={() => onSelectBus(bid)}
                className="cursor-pointer"
              >
                {isSelected && (
                  <circle r="20" fill={markerColor} fillOpacity="0.2" stroke={markerColor} strokeWidth="1.5" />
                )}
                <circle r="12" fill={markerColor} stroke="#FFFFFF" strokeWidth="2.5" />
                <text
                  y="3.5"
                  textAnchor="middle"
                  fontSize="9"
                  fontWeight="700"
                  fill="#FFFFFF"
                >
                  {bus.route_number ? bus.route_number.replace('R-', '') : 'BUS'}
                </text>
                <g transform="translate(0, -18)">
                  <rect
                    x="-46"
                    y="-14"
                    width="92"
                    height="16"
                    rx="4"
                    fill="#0B3B60"
                    fillOpacity="0.92"
                  />
                  <text y="-3" textAnchor="middle" fontSize="9.5" fontWeight="600" fill="#FFFFFF">
                    {bus.registration_number}
                  </text>
                </g>
              </g>
            );
          })}
        </svg>

        <div className="px-4 py-2.5 bg-white border-t border-slate-200 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
          <div className="flex items-center gap-2">
            <Navigation className="w-3.5 h-3.5 text-[#1A6B8E]" />
            <span>
              Plotted: <strong>{positionedBuses.length}</strong> buses with coordinates across{' '}
              <strong>{routes.length}</strong> corridors
            </span>
          </div>
          {missingGpsBuses.length > 0 && (
            <span className="inline-flex items-center gap-1.5 text-amber-700 font-medium">
              <Radio className="w-3.5 h-3.5" />
              {missingGpsBuses.length} bus(es) have no GPS coordinates yet (honest Pending / Offline state)
            </span>
          )}
        </div>
      </div>

      {/* Quick selectable bus strip */}
      <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
        {buses.slice(0, 6).map((b) => {
          const bid = b.bus_id ?? b.id;
          const active = bid === selectedBusId;
          return (
            <button
              key={bid}
              type="button"
              onClick={() => onSelectBus(bid)}
              className={`text-left rounded-xl border p-3 transition-colors ${
                active ? 'border-[#0B3B60] bg-[#0B3B60]/5' : 'border-slate-200 hover:bg-slate-50'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 font-bold text-xs text-[#0B3B60]">
                  <Bus className="w-3.5 h-3.5" />
                  <span>{b.registration_number}</span>
                </div>
                <span
                  className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                    b.tracking_status === 'running'
                      ? 'bg-emerald-50 text-emerald-700'
                      : b.tracking_status === 'stopped'
                      ? 'bg-amber-50 text-amber-700'
                      : 'bg-rose-50 text-rose-700'
                  }`}
                >
                  {b.tracking_status}
                </span>
              </div>
              <div className="text-[11px] text-slate-600 mt-1 flex items-center gap-1">
                <MapPin className="w-3 h-3 text-slate-400 shrink-0" />
                {typeof b.latitude === 'number'
                  ? `${b.latitude.toFixed(4)}, ${b.longitude.toFixed(4)} • ${b.speed_kmph ?? 0} km/h`
                  : 'No GPS signal received yet'}
              </div>
              <div className="text-[10px] text-slate-500 mt-0.5">
                GPS Health: <strong>{b.gps_health}</strong>
                {b.gps_signal_age_min !== null && b.gps_signal_age_min !== undefined
                  ? ` (${b.gps_signal_age_min}m ago)`
                  : ''}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
};
