import React, { useState } from 'react';
import { MapPin, Camera, CreditCard, CheckCircle2, Plus, ArrowRight, Bus } from 'lucide-react';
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
import { formatINR } from '../../utils/format';
import { Modal } from '../../components/common/Modal';
import { BusinessLocation } from '../../types';

export function LocationsPage() {
  const { locations, selectedLocationId, setSelectedLocationId, addLocation } = useAppContext();
  const [addOpen, setAddOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [form, setForm] = useState({
    name: '',
    industry: 'Retail' as BusinessLocation['industry'],
    city: '',
    address: '',
    pincode: '',
  });

  const handleAddLocation = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const cleanPin = form.pincode.trim();
    if (cleanPin && !/^[0-9]{6}$/.test(cleanPin)) {
      setFormError('Please enter a valid 6-digit pincode (e.g. 560038).');
      return;
    }
    setSaving(true);
    try {
      await addLocation({
        name: form.name,
        industry: form.industry,
        city: form.city,
        address: form.address,
        pincode: cleanPin || undefined,
        camerasCount: 0,
        posTerminalsCount: 0,
        visitorsToday: 0,
        salesToday: 0,
        transactionsToday: 0,
        occupancyCurrent: 0,
        occupancyCapacity: 100,
      });
      setForm({ name: '', industry: 'Retail', city: '', address: '', pincode: '' });
      setAddOpen(false);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Unable to save location.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white rounded-2xl border border-slate-200 p-4">
        <div className="flex items-center gap-2.5">
          <h2 className="text-sm font-bold text-[#0B3B60]">
            Multi-Location Directory ({locations.length})
          </h2>
        </div>

        <div className="flex items-center gap-2">
          {selectedLocationId !== 'all' && (
            <button
              type="button"
              onClick={() => setSelectedLocationId('all')}
              className="px-3 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Show All Locations
            </button>
          )}
          <button
            type="button"
            onClick={() => setAddOpen(true)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#1A6B8E] hover:bg-[#1A6B8E] text-white text-xs font-semibold"
          >
            <Plus className="w-4 h-4" />
            <span>Add Location</span>
          </button>
        </div>
      </div>

      {/* Location Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
        {locations.map((loc) => {
          const isSelected = selectedLocationId === loc.id;
          return (
            <div
              key={loc.id}
              className={`rounded-2xl bg-white border p-6 flex flex-col justify-between transition-all ${
                isSelected
                  ? 'border-[#1A6B8E] ring-2 ring-[#1A6B8E]/15 shadow-sm'
                  : 'border-slate-200 hover:border-slate-300'
              }`}
            >
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-blue-50 text-[#1A6B8E]">
                      {loc.industry === 'Bus' && <Bus className="w-3 h-3" />}
                      {loc.industry === 'Bus' ? 'Bus / Transit' : loc.industry}
                    </span>
                    <h3 className="mt-2 text-base font-bold text-[#0B3B60]">{loc.name}</h3>
                    <p className="text-xs text-slate-500 flex items-center gap-1 mt-0.5">
                      <MapPin className="w-3.5 h-3.5 text-slate-400" />
                      <span>
                        {loc.address}, {loc.city}
                        {loc.pincode ? ` - ${loc.pincode}` : ''}
                      </span>
                    </p>
                  </div>
                  {isSelected && (
                    <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full">
                      <CheckCircle2 className="w-3 h-3" /> Active
                    </span>
                  )}
                </div>

                <div className="mt-5 grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-xl bg-[#F8FAFC] border border-slate-200/80 p-3">
                    <p className="text-slate-500">Visitors Today</p>
                    <p className="text-lg font-bold text-[#0B3B60] tabular-nums mt-0.5">
                      {loc.visitorsToday}
                    </p>
                  </div>
                  <div className="rounded-xl bg-[#F8FAFC] border border-slate-200/80 p-3">
                    <p className="text-slate-500">Sales Today</p>
                    <p className="text-lg font-bold text-[#0B3B60] tabular-nums mt-0.5">
                      {formatINR(loc.salesToday)}
                    </p>
                  </div>
                </div>

                <div className="mt-4 flex items-center justify-between text-xs text-slate-600 pt-3 border-t border-slate-100">
                  <span className="inline-flex items-center gap-1.5">
                    <Camera className="w-3.5 h-3.5 text-[#1A6B8E]" />
                    <span>{loc.camerasCount} Camera(s)</span>
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <CreditCard className="w-3.5 h-3.5 text-emerald-600" />
                    <span>{loc.posTerminalsCount} POS Terminal(s)</span>
                  </span>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setSelectedLocationId(isSelected ? 'all' : loc.id)}
                className={`mt-5 w-full inline-flex items-center justify-center gap-1.5 py-2 px-4 rounded-xl text-xs font-semibold transition-colors ${
                  isSelected
                    ? 'bg-slate-100 text-[#0B3B60] hover:bg-slate-200'
                    : 'bg-[#0B3B60] text-white hover:bg-[#182749]'
                }`}
              >
                <span>{isSelected ? 'Reset to All Locations' : 'Switch to This Location'}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          );
        })}
      </div>

      {/* Location-wise Performance Comparison */}
      <div className="rounded-2xl bg-white border border-slate-200 p-6">
        <div className="mb-4">
          <h3 className="text-base font-bold text-[#0B3B60]">
            Location-Wise Performance Comparison
          </h3>
          <p className="text-xs text-slate-500">
            Side-by-side sales and visitor volume across registered locations
          </p>
        </div>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={locations}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#64748B' }} />
              <YAxis yAxisId="left" tick={{ fontSize: 11, fill: '#64748B' }} />
              <YAxis
                yAxisId="right"
                orientation="right"
                tick={{ fontSize: 11, fill: '#64748B' }}
                tickFormatter={(v) => `₹${Math.round(v / 1000)}k`}
              />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              <Bar yAxisId="left" dataKey="visitorsToday" name="Visitors (Today)" fill="#1A6B8E" radius={[4, 4, 0, 0]} />
              <Bar yAxisId="right" dataKey="salesToday" name="Sales (₹)" fill="#10B981" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Add Location Modal */}
      <Modal
        open={addOpen}
        onClose={() => setAddOpen(false)}
        title="Add Business Location or Bus Unit"
        subtitle="Creates a store, venue, or bus fleet unit in your workspace."
      >
        <form onSubmit={handleAddLocation} className="space-y-4">
          <div className="flex items-center justify-between rounded-xl bg-[#F8FAFC] border border-slate-200 px-3 py-2">
            <span className="text-[11px] text-slate-600 inline-flex items-center gap-1.5">
              <Bus className="w-3.5 h-3.5 text-[#1A6B8E]" />
              <span>Adding a passenger bus or transit route?</span>
            </span>
            <button
              type="button"
              onClick={() =>
                setForm({
                  name: 'Express Bus Route 42A (KA-01-F-1042)',
                  industry: 'Bus',
                  city: 'Bengaluru',
                  address: 'Majestic – Electronic City Corridor',
                  pincode: '560009',
                })
              }
              className="text-[11px] font-semibold text-[#1A6B8E] hover:underline"
            >
              Fill Bus Preset
            </button>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Location / Bus Name
            </label>
            <input
              type="text"
              required
              placeholder="e.g. Skyline Mall Kiosk"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 outline-none"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Industry</label>
              <select
                value={form.industry}
                onChange={(e) =>
                  setForm({
                    ...form,
                    industry: e.target.value as BusinessLocation['industry'],
                  })
                }
                className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 bg-white outline-none"
              >
                <option value="Retail">Retail</option>
                <option value="Hotel">Hotel</option>
                <option value="Restaurant">Restaurant</option>
                <option value="Shopping Mall">Shopping Mall</option>
                <option value="Hostel">Hostel</option>
                <option value="Commercial Building">Commercial Building</option>
                <option value="Bus">Bus / Transit</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">City</label>
              <input
                type="text"
                required
                placeholder="e.g. Hyderabad"
                value={form.city}
                onChange={(e) => setForm({ ...form, city: e.target.value })}
                className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 outline-none"
              />
            </div>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Address</label>
              <input
                type="text"
                required
                minLength={2}
                placeholder="Street / Wing"
                value={form.address}
                onChange={(e) => setForm({ ...form, address: e.target.value })}
                className="w-full px-3 py-2 text-sm rounded-xl border border-slate-200 outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Pincode</label>
              <input
                type="text"
                required
                inputMode="numeric"
                maxLength={6}
                placeholder="e.g. 560038"
                value={form.pincode}
                onChange={(e) =>
                  setForm({ ...form, pincode: e.target.value.replace(/\D/g, '').slice(0, 6) })
                }
                className="w-full px-3 py-2 text-sm font-mono rounded-xl border border-slate-200 outline-none"
              />
            </div>
          </div>
          {formError && (
            <p className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
              {formError}
            </p>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => {
                setFormError(null);
                setAddOpen(false);
              }}
              className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 rounded-xl bg-[#1A6B8E] hover:bg-[#0B3B60] disabled:opacity-60 text-white text-xs font-semibold"
            >
              {saving ? 'Saving...' : 'Save Location'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
