import { useState } from 'react';
import {
  CreditCard,
  RefreshCw,
  AlertTriangle,
  Settings2,
  Plus,
} from 'lucide-react';
import { useAppContext } from '../../context/AppContext';
import { API_CONFIG } from '../../services/apiClient';
import { Modal } from '../../components/common/Modal';
import { formatINR } from '../../utils/format';
import {
  DeviceActionModal,
  DeviceModalMode,
} from '../../components/dashboard/DeviceActionModal';
import { ManagedDevice } from '../../types';

export function PosIntegrationsPage() {
  const {
    devices,
    locations,
    transactions,
    posIntegrations,
    backendMode,
    connectPosIntegration,
    syncPosIntegration,
  } = useAppContext();

  const [addPosOpen, setAddPosOpen] = useState(false);
  const [posForm, setPosForm] = useState({
    locationId: locations[0]?.id || '',
    terminalLabel: 'POS Terminal 1',
    providerName: 'Generic Webhook',
    apiKey: '',
    webhookSecret: '',
  });

  const [modalDevice, setModalDevice] = useState<ManagedDevice | null>(null);
  const [modalMode, setModalMode] = useState<DeviceModalMode>(null);
  const [syncMessage, setSyncMessage] = useState<string | null>(null);

  const posCards = posIntegrations.map((item) => ({
    key: `pos-${item.id}`,
    backendId: item.id,
    terminalCode: item.terminal_code,
    title: item.terminal_label,
    device: devices.find((d) => d.id === item.terminal_code),
    provider: item.provider_name,
    webhookUrl: `${API_CONFIG.baseUrl}/pos/webhook/${item.id}`,
    salesToday: item.sales_today,
    txCount: item.transactions_today,
    statusLabel: item.status,
    lastSync: item.last_synced_at
      ? new Date(item.last_synced_at).toLocaleString()
      : 'Awaiting live webhook/sync',
  }));

  return (
    <div className="space-y-6">
      <div className="rounded-2xl bg-white border border-slate-200 px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-slate-700">
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="w-4 h-4 text-[#1A6B8E] shrink-0 mt-0.5" />
          <span>
            <strong>POS Integration Status:</strong>{' '}
            {backendMode === 'api'
              ? `Connected to FastAPI (${posIntegrations.length} registered terminal(s)).`
              : 'Waiting for FastAPI backend connection.'}
          </span>
        </div>
        {backendMode === 'api' && (
          <button
            type="button"
            onClick={() => {
              setPosForm((f) => ({
                ...f,
                locationId: locations[0]?.id || f.locationId,
                terminalLabel: `POS Terminal ${posIntegrations.length + 1}`,
              }));
              setAddPosOpen(true);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0B3B60] text-white text-xs font-semibold shrink-0"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add POS Terminal</span>
          </button>
        )}
      </div>

      {syncMessage && (
        <div className="rounded-xl bg-blue-50 border border-blue-200 px-4 py-3 text-xs text-blue-900 flex items-center justify-between">
          <span>{syncMessage}</span>
          <button
            type="button"
            onClick={() => setSyncMessage(null)}
            className="font-semibold text-[#1A6B8E] hover:underline ml-4"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Registered POS Terminal Cards */}
      {posCards.length === 0 ? (
        <div className="rounded-2xl bg-white border border-slate-200 p-8 text-center space-y-2">
          <CreditCard className="w-8 h-8 text-slate-400 mx-auto" />
          <p className="text-sm font-semibold text-[#0B3B60]">No POS Terminals Connected</p>
          <p className="text-xs text-slate-500">
            Click &ldquo;Add POS Terminal&rdquo; to connect a POS webhook or API integration to your workspace.
          </p>
        </div>
      ) : (
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {posCards.map((card) => (
          <div
            key={card.key}
            className="rounded-2xl bg-white border border-slate-200 p-6 shadow-2xs flex flex-col justify-between space-y-5"
          >
            <div>
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3">
                  <div className="w-11 h-11 rounded-xl bg-[#0B3B60] text-white flex items-center justify-center">
                    <CreditCard className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-base font-bold text-[#0B3B60]">{card.title}</h2>
                      <span className="font-mono text-xs text-slate-500">
                        ({card.terminalCode})
                      </span>
                    </div>
                    <p className="text-xs text-slate-500">{card.provider}</p>
                  </div>
                </div>

                <span
                  className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                    card.statusLabel === 'Online'
                      ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                      : 'bg-amber-50 border-amber-200 text-amber-800'
                  }`}
                >
                  {card.statusLabel}
                </span>
              </div>

              <div className="mt-5 grid grid-cols-2 gap-3">
                <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-3.5">
                  <p className="text-[11px] text-slate-500">Today&apos;s Sales</p>
                  <p className="text-xl font-bold text-[#0B3B60] tabular-nums mt-0.5">
                    {formatINR(card.salesToday)}
                  </p>
                </div>
                <div className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-3.5">
                  <p className="text-[11px] text-slate-500">Transactions Today</p>
                  <p className="text-xl font-bold text-[#0B3B60] tabular-nums mt-0.5">
                    {card.txCount}
                  </p>
                </div>
              </div>

              <div className="mt-4 space-y-2 text-xs">
                <div className="flex items-center justify-between py-1.5 border-b border-slate-100">
                  <span className="text-slate-500">Provider</span>
                  <span className="font-semibold text-[#0B3B60]">{card.provider}</span>
                </div>
                <div className="flex items-center justify-between py-1.5 border-b border-slate-100">
                  <span className="text-slate-500">Last Synchronization</span>
                  <span className="text-slate-700 inline-flex items-center gap-1">
                    <RefreshCw className="w-3 h-3 text-[#1A6B8E]" />
                    {card.lastSync}
                  </span>
                </div>
                <div className="flex items-center justify-between py-1.5">
                  <span className="text-slate-500">Webhook Endpoint</span>
                  <span className="font-mono text-[11px] text-slate-600 truncate max-w-[240px]" title={card.webhookUrl}>
                    {card.webhookUrl}
                  </span>
                </div>
              </div>
            </div>

            <div className="pt-4 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                onClick={async () => {
                  await syncPosIntegration(card.backendId);
                  setSyncMessage(`Sync check completed for ${card.title} (${card.terminalCode}).`);
                }}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#0B3B60] hover:bg-[#082C48] text-white text-xs font-semibold transition-colors"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Trigger Sync Check</span>
              </button>

              {card.device && (
                <button
                  type="button"
                  onClick={() => {
                    setModalDevice(card.device!);
                    setModalMode('configure');
                  }}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-semibold"
                >
                  <Settings2 className="w-3.5 h-3.5" />
                  <span>Configure API</span>
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
      )}

      {/* Synced Transaction History */}
      <div className="rounded-2xl bg-white border border-slate-200 overflow-hidden shadow-2xs">
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-[#0B3B60]">POS Transaction History</h3>
            <p className="text-xs text-slate-500">Live transactions across connected terminals</p>
          </div>
          <span className="text-[11px] font-medium text-slate-600 bg-slate-100 rounded px-2 py-0.5">
            {transactions.length} Record(s)
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <th className="py-3 px-5">Transaction ID</th>
                <th className="py-3 px-5">POS Source</th>
                <th className="py-3 px-5">Provider</th>
                <th className="py-3 px-5">Date &amp; Time</th>
                <th className="py-3 px-5">Amount</th>
                <th className="py-3 px-5">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {transactions.map((t) => (
                <tr key={t.id} className="hover:bg-slate-50/70">
                  <td className="py-3 px-5 font-mono font-semibold text-[#0B3B60]">{t.id}</td>
                  <td className="py-3 px-5 font-semibold text-[#1A6B8E]">{t.posSource}</td>
                  <td className="py-3 px-5 text-slate-600">{t.providerName}</td>
                  <td className="py-3 px-5 font-mono text-slate-600">{t.timestamp}</td>
                  <td className="py-3 px-5 font-semibold text-[#0B3B60] tabular-nums">
                    {formatINR(t.amount)}
                  </td>
                  <td className="py-3 px-5">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        t.status === 'Completed'
                          ? 'bg-emerald-50 text-emerald-700'
                          : t.status === 'Pending'
                          ? 'bg-amber-50 text-amber-800'
                          : 'bg-rose-50 text-rose-700'
                      }`}
                    >
                      {t.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <DeviceActionModal
        device={modalDevice}
        mode={modalMode}
        onClose={() => {
          setModalDevice(null);
          setModalMode(null);
        }}
      />

      <Modal
        open={addPosOpen}
        onClose={() => setAddPosOpen(false)}
        title="Add Dynamic POS Integration"
        subtitle="Credentials are encrypted with Fernet before saving to the database."
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await connectPosIntegration(posForm);
            setAddPosOpen(false);
          }}
          className="space-y-4"
        >
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Business Location
            </label>
            <select
              value={posForm.locationId}
              onChange={(e) => setPosForm({ ...posForm, locationId: e.target.value })}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 bg-white outline-none"
            >
              {locations.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Terminal Label
              </label>
              <input
                type="text"
                required
                value={posForm.terminalLabel}
                onChange={(e) => setPosForm({ ...posForm, terminalLabel: e.target.value })}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                POS Provider
              </label>
              <select
                value={posForm.providerName}
                onChange={(e) => setPosForm({ ...posForm, providerName: e.target.value })}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 bg-white outline-none"
              >
                <option value="Demo POS Provider 1">Demo POS Provider 1</option>
                <option value="Demo POS Provider 2">Demo POS Provider 2</option>
                <option value="Generic Webhook">Generic Webhook</option>
              </select>
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              API Key (optional — encrypted at rest)
            </label>
            <input
              type="password"
              value={posForm.apiKey}
              onChange={(e) => setPosForm({ ...posForm, apiKey: e.target.value })}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Webhook Secret (min 8 chars, optional)
            </label>
            <input
              type="password"
              minLength={8}
              value={posForm.webhookSecret}
              onChange={(e) => setPosForm({ ...posForm, webhookSecret: e.target.value })}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 outline-none"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setAddPosOpen(false)}
              className="px-4 py-2 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-lg bg-[#0B3B60] text-white text-xs font-semibold"
            >
              Connect POS Terminal
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
