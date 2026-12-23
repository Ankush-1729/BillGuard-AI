import React, { useCallback, useEffect, useState } from 'react';
import { Plus } from 'lucide-react';
import { Modal } from '../../components/common/Modal';
import {
  AdminErrorBanner,
  AdminLoadingBlock,
  AdminPageHeader,
  AdminStatusBadge,
  formatDateTime,
} from '../../components/admin/AdminUI';
import { adminApi } from '../../services/adminApi';

export function AdminSupportPage() {
  const [tickets, setTickets] = useState<any[]>([]);
  const [customers, setCustomers] = useState<any[]>([]);
  const [teams, setTeams] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const [accountId, setAccountId] = useState('');
  const [teamId, setTeamId] = useState('');
  const [subject, setSubject] = useState('');
  const [priority, setPriority] = useState('medium');

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [tRes, cRes, teamRes] = await Promise.all([
        adminApi.getSupportTickets(),
        adminApi.getCustomers(),
        adminApi.getTeams(),
      ]);
      setTickets(tRes.items);
      setCustomers(cRes.items);
      setTeams(teamRes.teams);
      if (!accountId && cRes.items.length > 0) setAccountId(String(cRes.items[0].id));
      if (!teamId && teamRes.teams.length > 0) setTeamId(String(teamRes.teams[0].id));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load support tickets.');
    } finally {
      setLoading(false);
    }
  }, [accountId, teamId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminApi.createSupportTicket({
        account_id: Number(accountId),
        assigned_team_id: teamId ? Number(teamId) : null,
        subject,
        priority,
      });
      setModalOpen(false);
      setSubject('');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create ticket.');
    }
  };

  const handleUpdateStatus = async (ticketId: number, status: string) => {
    try {
      await adminApi.updateSupportTicket(ticketId, { status });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update ticket.');
    }
  };

  return (
    <div>
      <AdminPageHeader
        title="Platform Support Desk"
        subtitle="Route customer hardware, camera, and POS incidents to the appropriate technical team."
        hasDemo={tickets.some((t) => t.is_demo)}
        onRefresh={load}
        refreshing={loading}
        actions={
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B60] hover:bg-[#134E7A] text-white px-3.5 py-2 text-xs font-semibold"
          >
            <Plus className="w-4 h-4" />
            Create Ticket
          </button>
        }
      />
      <AdminErrorBanner message={error} />

      {loading && tickets.length === 0 ? (
        <AdminLoadingBlock />
      ) : (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase text-slate-500">
                <th className="py-3 px-4">Ticket & Subject</th>
                <th className="py-3 px-4">Customer</th>
                <th className="py-3 px-4">Assigned Team</th>
                <th className="py-3 px-4">Priority</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Updated</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {tickets.map((t) => (
                <tr key={t.id}>
                  <td className="py-3.5 px-4">
                    <div className="flex items-center gap-2 font-semibold text-[#0B3B60]">
                      <span>{t.ticket_code}</span>
                    </div>
                    <div className="text-xs text-slate-700">{t.subject}</div>
                  </td>
                  <td className="py-3.5 px-4 text-xs text-slate-700">{t.customer_name}</td>
                  <td className="py-3.5 px-4 text-xs text-slate-600">{t.assigned_team_name || 'Unassigned'}</td>
                  <td className="py-3.5 px-4"><AdminStatusBadge value={t.priority} /></td>
                  <td className="py-3.5 px-4">
                    <select
                      value={t.status}
                      onChange={(e) => handleUpdateStatus(t.id, e.target.value)}
                      className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs bg-white text-slate-700"
                    >
                      <option value="open">Open</option>
                      <option value="in_progress">In Progress</option>
                      <option value="resolved">Resolved</option>
                      <option value="closed">Closed</option>
                    </select>
                  </td>
                  <td className="py-3.5 px-4 text-xs text-slate-500">{formatDateTime(t.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Log Support Ticket">
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Customer</label>
            <select value={accountId} onChange={(e) => setAccountId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
              {customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Assign Team</label>
            <select value={teamId} onChange={(e) => setTeamId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
              <option value="">Unassigned</option>
              {teams.map((tm) => <option key={tm.id} value={tm.id}>{tm.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Subject</label>
            <input type="text" required value={subject} onChange={(e) => setSubject(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Priority</label>
            <select value={priority} onChange={(e) => setPriority(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600">Cancel</button>
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Create Ticket</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
