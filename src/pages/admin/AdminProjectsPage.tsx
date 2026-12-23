import React, { useCallback, useEffect, useState } from 'react';
import { Lock, Plus } from 'lucide-react';
import { Modal } from '../../components/common/Modal';
import { useAdminContext } from '../../components/admin/AdminLayout';
import {
  AdminErrorBanner,
  AdminLoadingBlock,
  AdminPageHeader,
  AdminStatusBadge,
} from '../../components/admin/AdminUI';
import { adminApi } from '../../services/adminApi';

export function AdminProjectsPage() {
  const { admin } = useAdminContext();
  const isSuperAdmin = admin.portal === 'super_admin' && admin.is_super_admin;

  const [projects, setProjects] = useState<any[]>([]);
  const [customers, setCustomers] = useState<any[]>([]);
  const [teams, setTeams] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const [accountId, setAccountId] = useState('');
  const [teamId, setTeamId] = useState('');
  const [title, setTitle] = useState('');
  const [scopeSummary, setScopeSummary] = useState('');
  const [targetDate, setTargetDate] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const projRes = await adminApi.getProjects();
      setProjects(projRes.items);
      if (isSuperAdmin) {
        const [custRes, teamRes] = await Promise.all([adminApi.getCustomers(), adminApi.getTeams()]);
        setCustomers(custRes.items);
        setTeams(teamRes.teams);
        if (!accountId && custRes.items.length > 0) setAccountId(String(custRes.items[0].id));
        if (!teamId && teamRes.teams.length > 0) setTeamId(String(teamRes.teams[0].id));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load deployment projects.');
    } finally {
      setLoading(false);
    }
  }, [isSuperAdmin, accountId, teamId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminApi.createProject({
        account_id: Number(accountId),
        assigned_team_id: teamId ? Number(teamId) : null,
        title,
        scope_summary: scopeSummary,
        status: 'planned',
        target_date: targetDate || undefined,
      });
      setModalOpen(false);
      setTitle('');
      setScopeSummary('');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create project.');
    }
  };

  const handleStatusChange = async (projectId: number, status: string) => {
    try {
      await adminApi.updateProject(projectId, { status });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update project status.');
    }
  };

  return (
    <div>
      <AdminPageHeader
        title={isSuperAdmin ? 'Customer Deployment Projects' : 'My Assigned Projects'}
        subtitle={
          isSuperAdmin
            ? 'Manage installation milestones and assign technical teams across customer deployments.'
            : 'Restricted engineering workspace: showing only projects explicitly assigned to your account.'
        }
        hasDemo={projects.some((p) => p.is_demo)}
        onRefresh={load}
        refreshing={loading}
        actions={
          isSuperAdmin ? (
            <button
              type="button"
              onClick={() => setModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B60] hover:bg-[#134E7A] text-white px-3.5 py-2 text-xs font-semibold"
            >
              <Plus className="w-4 h-4" />
              New Project
            </button>
          ) : undefined
        }
      />

      {!isSuperAdmin && (
        <div className="mb-5 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs text-sky-800 flex items-center gap-2">
          <Lock className="w-4 h-4 shrink-0" />
          <span>
            Technical Team isolation active: access to unassigned projects, customer billing, and platform settings is blocked by backend RBAC.
          </span>
        </div>
      )}

      <AdminErrorBanner message={error} />

      {loading && projects.length === 0 ? (
        <AdminLoadingBlock />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {projects.map((p) => (
            <div key={p.id} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm flex flex-col justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-[#1A6B8E]">{p.project_code}</span>
                  </div>
                  <AdminStatusBadge value={p.status} />
                </div>
                <h3 className="text-base font-bold text-[#0B3B60] mt-2">{p.title}</h3>
                <p className="text-xs text-slate-600 mt-1">{p.scope_summary}</p>
                <div className="mt-3 text-xs text-slate-500 space-y-1">
                  <div>Customer: <strong className="text-slate-700">{p.customer_name}</strong></div>
                  <div>Assigned Team: <strong className="text-slate-700">{p.assigned_team_name || 'Unassigned'}</strong></div>
                  <div>Target Go-Live: <strong className="text-slate-700">{p.target_date || 'TBD'}</strong></div>
                </div>
              </div>

              <div className="pt-3 border-t border-slate-100 flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">Update Milestone:</span>
                <select
                  value={p.status}
                  onChange={(e) => handleStatusChange(p.id, e.target.value)}
                  className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs bg-white text-slate-700"
                >
                  <option value="planned">Planned</option>
                  <option value="in_progress">In Progress</option>
                  <option value="blocked">Blocked</option>
                  <option value="completed">Completed</option>
                </select>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Create Deployment Project">
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Customer</label>
            <select value={accountId} onChange={(e) => setAccountId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
              {customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Assigned Team</label>
            <select value={teamId} onChange={(e) => setTeamId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
              <option value="">Unassigned</option>
              {teams.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Project Title</label>
            <input type="text" required value={title} onChange={(e) => setTitle(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Scope Summary</label>
            <textarea required rows={2} value={scopeSummary} onChange={(e) => setScopeSummary(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Target Date</label>
            <input type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600">Cancel</button>
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Create Project</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
