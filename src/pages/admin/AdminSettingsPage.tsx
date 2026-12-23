import { useCallback, useEffect, useState } from 'react';
import { Save } from 'lucide-react';
import {
  AdminErrorBanner,
  AdminLoadingBlock,
  AdminPageHeader,
  formatDateTime,
} from '../../components/admin/AdminUI';
import { adminApi } from '../../services/adminApi';

export function AdminSettingsPage() {
  const [items, setItems] = useState<any[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [savingKey, setSavingKey] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await adminApi.getSettings();
      setItems(res.items);
      const map: Record<string, string> = {};
      res.items.forEach((s) => {
        map[s.key] = JSON.stringify(s.value_json, null, 2);
      });
      setDrafts(map);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load platform settings.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSave = async (item: any) => {
    setSavingKey(item.key);
    setError(null);
    setSavedNotice(null);
    try {
      const parsed = JSON.parse(drafts[item.key] || '{}');
      await adminApi.updateSetting(item.key, {
        value_json: parsed,
        description: item.description,
      });
      setSavedNotice(`Saved setting "${item.key}" and recorded audit log.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Invalid JSON or unable to save setting.');
    } finally {
      setSavingKey(null);
    }
  };

  return (
    <div>
      <AdminPageHeader
        title="Platform Settings & Policies"
        subtitle="Global onboarding, GST tax, and biometric retention defaults stored in SQLite and audited on every update."
        onRefresh={load}
        refreshing={loading}
      />
      <AdminErrorBanner message={error} />
      {savedNotice && (
        <div className="mb-5 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-700">
          {savedNotice}
        </div>
      )}

      {loading && items.length === 0 ? (
        <AdminLoadingBlock />
      ) : (
        <div className="space-y-5">
          {items.map((item) => (
            <div key={item.key} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
                <div>
                  <h3 className="text-sm font-bold text-[#0B3B60] font-mono">{item.key}</h3>
                  <p className="text-xs text-slate-500 mt-0.5">{item.description}</p>
                </div>
                <span className="text-[11px] text-slate-400">Updated {formatDateTime(item.updated_at)}</span>
              </div>

              <textarea
                rows={4}
                value={drafts[item.key] ?? ''}
                onChange={(e) => setDrafts((prev) => ({ ...prev, [item.key]: e.target.value }))}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 p-3 font-mono text-xs text-slate-800 focus:border-[#1A6B8E] focus:outline-none"
              />

              <div className="mt-3 flex justify-end">
                <button
                  type="button"
                  disabled={savingKey === item.key}
                  onClick={() => handleSave(item)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B60] hover:bg-[#134E7A] text-white px-4 py-2 text-xs font-semibold disabled:opacity-50"
                >
                  <Save className="w-3.5 h-3.5" />
                  {savingKey === item.key ? 'Saving...' : 'Save Policy'}
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
