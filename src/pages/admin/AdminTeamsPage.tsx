import React, { useCallback, useEffect, useState } from 'react';
import { Plus, UserPlus } from 'lucide-react';
import { Modal } from '../../components/common/Modal';
import {
  AdminErrorBanner,
  AdminLoadingBlock,
  AdminPageHeader,
} from '../../components/admin/AdminUI';
import { adminApi } from '../../services/adminApi';

export function AdminTeamsPage() {
  const [teams, setTeams] = useState<any[]>([]);
  const [projects, setProjects] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [teamModal, setTeamModal] = useState(false);
  const [memberModal, setMemberModal] = useState(false);
  const [assignMember, setAssignMember] = useState<any | null>(null);
  const [assignIds, setAssignIds] = useState<number[]>([]);

  const [teamName, setTeamName] = useState('');
  const [specialty, setSpecialty] = useState('');
  const [leadName, setLeadName] = useState('');

  const [memberTeamId, setMemberTeamId] = useState('');
  const [memberName, setMemberName] = useState('');
  const [memberEmail, setMemberEmail] = useState('');
  const [memberRole, setMemberRole] = useState('Deployment Engineer');
  const [memberPassword, setMemberPassword] = useState('');
  const [selectedProjectIds, setSelectedProjectIds] = useState<number[]>([]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [teamRes, projRes] = await Promise.all([adminApi.getTeams(), adminApi.getProjects()]);
      setTeams(teamRes.teams);
      setProjects(projRes.items);
      if (!memberTeamId && teamRes.teams.length > 0) {
        setMemberTeamId(String(teamRes.teams[0].id));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load technical teams.');
    } finally {
      setLoading(false);
    }
  }, [memberTeamId]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreateTeam = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminApi.createTeam({ name: teamName, specialty, lead_name: leadName });
      setTeamModal(false);
      setTeamName('');
      setSpecialty('');
      setLeadName('');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to create team.');
    }
  };

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminApi.addTeamMember({
        team_id: Number(memberTeamId),
        full_name: memberName,
        email: memberEmail,
        role_title: memberRole,
        assigned_project_ids: selectedProjectIds,
        password: memberPassword || undefined,
      });
      setMemberModal(false);
      setMemberName('');
      setMemberEmail('');
      setMemberPassword('');
      setSelectedProjectIds([]);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to add team member.');
    }
  };

  const toggleProject = (pid: number) => {
    setSelectedProjectIds((prev) =>
      prev.includes(pid) ? prev.filter((id) => id !== pid) : [...prev, pid]
    );
  };

  return (
    <div>
      <AdminPageHeader
        title="Technical Teams & Scoped Access"
        subtitle="Organize vision & POS engineering squads and restrict engineer logins to assigned projects only."
        hasDemo={teams.some((t) => t.is_demo)}
        onRefresh={load}
        refreshing={loading}
        actions={
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setMemberModal(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-[#0B3B60] px-3 py-2 text-xs font-semibold"
            >
              <UserPlus className="w-3.5 h-3.5" />
              Add Engineer
            </button>
            <button
              type="button"
              onClick={() => setTeamModal(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0B3B60] hover:bg-[#134E7A] text-white px-3.5 py-2 text-xs font-semibold"
            >
              <Plus className="w-4 h-4" />
              New Team
            </button>
          </div>
        }
      />
      <AdminErrorBanner message={error} />

      {loading && teams.length === 0 ? (
        <AdminLoadingBlock />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {teams.map((team) => (
            <div key={team.id} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
              <div className="flex items-start justify-between gap-2 pb-4 border-b border-slate-100">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-base font-bold text-[#0B3B60]">{team.name}</h3>
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">{team.specialty} • Lead: {team.lead_name}</p>
                </div>
                <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
                  {team.members.length} members
                </span>
              </div>

              <div className="mt-4 space-y-3">
                {team.members.length === 0 ? (
                  <p className="text-xs text-slate-500">No engineers assigned to this team yet.</p>
                ) : (
                  team.members.map((m: any) => (
                    <div key={m.id} className="rounded-xl border border-slate-100 bg-slate-50/70 p-3">
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <div className="text-sm font-semibold text-[#0B3B60]">{m.full_name}</div>
                          <div className="text-xs text-slate-500">{m.email} • {m.role_title}</div>
                        </div>
                        <button
                          type="button"
                          onClick={() => {
                            setAssignMember(m);
                            setAssignIds(m.assigned_project_ids || []);
                          }}
                          className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-[#0B3B60] hover:bg-slate-100"
                        >
                          Assign Projects
                        </button>
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {m.assigned_projects.length === 0 ? (
                          <span className="text-[11px] text-slate-400">No projects assigned</span>
                        ) : (
                          m.assigned_projects.map((p: any) => (
                            <span
                              key={p.id}
                              className="inline-flex items-center rounded-md bg-white border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-[#0B3B60]"
                            >
                              {p.project_code}
                            </span>
                          ))
                        )}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={teamModal} onClose={() => setTeamModal(false)} title="Create Technical Team">
        <form onSubmit={handleCreateTeam} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Team Name</label>
            <input type="text" required value={teamName} onChange={(e) => setTeamName(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Specialty</label>
            <input type="text" required value={specialty} onChange={(e) => setSpecialty(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Team Lead</label>
            <input type="text" required value={leadName} onChange={(e) => setLeadName(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setTeamModal(false)} className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600">Cancel</button>
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Create Team</button>
          </div>
        </form>
      </Modal>

      <Modal open={memberModal} onClose={() => setMemberModal(false)} title="Add Engineer & Assign Projects">
        <form onSubmit={handleAddMember} className="space-y-3.5">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Team</label>
            <select value={memberTeamId} onChange={(e) => setMemberTeamId(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm bg-white">
              {teams.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
              <input type="text" required value={memberName} onChange={(e) => setMemberName(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Role Title</label>
              <input type="text" required value={memberRole} onChange={(e) => setMemberRole(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Email</label>
            <input type="email" required value={memberEmail} onChange={(e) => setMemberEmail(e.target.value)} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Portal Password (Optional, enables /admin/login tech sign-in)</label>
            <input type="password" value={memberPassword} onChange={(e) => setMemberPassword(e.target.value)} minLength={8} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm" placeholder="Minimum 8 characters" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">Allowed Project Scope</label>
            <div className="max-h-36 overflow-y-auto space-y-1.5 border border-slate-200 rounded-lg p-2.5">
              {projects.map((p) => (
                <label key={p.id} className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={selectedProjectIds.includes(p.id)}
                    onChange={() => toggleProject(p.id)}
                  />
                  <span><strong>{p.project_code}</strong> — {p.title}</span>
                </label>
              ))}
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setMemberModal(false)} className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600">Cancel</button>
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">Add Engineer</button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(assignMember)}
        onClose={() => setAssignMember(null)}
        title={`Assign Projects — ${assignMember?.full_name || ''}`}
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!assignMember) return;
            try {
              await adminApi.assignMemberProjects(assignMember.id, assignIds);
              setAssignMember(null);
              await load();
            } catch (err) {
              setError(err instanceof Error ? err.message : 'Unable to update assigned projects.');
            }
          }}
          className="space-y-4"
        >
          <div className="max-h-48 overflow-y-auto space-y-2 border border-slate-200 rounded-lg p-3">
            {projects.map((p) => (
              <label key={p.id} className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={assignIds.includes(p.id)}
                  onChange={() =>
                    setAssignIds((prev) =>
                      prev.includes(p.id) ? prev.filter((id) => id !== p.id) : [...prev, p.id]
                    )
                  }
                />
                <span>
                  <strong>{p.project_code}</strong> — {p.title}
                </span>
              </label>
            ))}
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setAssignMember(null)}
              className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-semibold text-slate-600"
            >
              Cancel
            </button>
            <button type="submit" className="rounded-lg bg-[#0B3B60] text-white px-4 py-2 text-xs font-semibold">
              Save Scope
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
