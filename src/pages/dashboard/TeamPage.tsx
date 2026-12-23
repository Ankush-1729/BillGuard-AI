import React, { useState } from 'react';
import {
  UserPlus,
  Shield,
  Mail,
  Camera,
  Upload,
  X,
  CheckCircle2,
  AlertCircle,
  Eye,
} from 'lucide-react';
import { useAppContext } from '../../context/AppContext';
import { Modal } from '../../components/common/Modal';
import { TeamMember, TeamMemberPhotos } from '../../types';

type AngleKey = keyof TeamMemberPhotos;

const ANGLE_SLOTS: { key: AngleKey; label: string; hint: string }[] = [
  { key: 'front', label: 'Front Angle', hint: 'Straight facing view' },
  { key: 'left', label: 'Left Angle', hint: '45°–90° left profile' },
  { key: 'right', label: 'Right Angle', hint: '45°–90° right profile' },
];

export function TeamPage() {
  const { teamMembers, addTeamMember, locations } = useAppContext();
  const [addOpen, setAddOpen] = useState(false);
  const [previewMember, setPreviewMember] = useState<TeamMember | null>(null);
  const [photoError, setPhotoError] = useState<string | null>(null);

  const [form, setForm] = useState({
    name: '',
    email: '',
    role: 'Store Analyst' as TeamMember['role'],
    locationAccess: 'All Locations',
  });

  const [photos, setPhotos] = useState<Partial<TeamMemberPhotos>>({});

  const uploadedCount = ANGLE_SLOTS.filter((s) => Boolean(photos[s.key])).length;

  const handlePhotoUpload = (angle: AngleKey, file: File | null) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setPhotos((prev) => ({ ...prev, [angle]: reader.result as string }));
        setPhotoError(null);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleRemovePhoto = (angle: AngleKey) => {
    setPhotos((prev) => {
      const next = { ...prev };
      delete next[angle];
      return next;
    });
  };

  const resetModal = () => {
    setForm({
      name: '',
      email: '',
      role: 'Store Analyst',
      locationAccess: 'All Locations',
    });
    setPhotos({});
    setPhotoError(null);
    setAddOpen(false);
  };

  const handleAddMember = (e: React.FormEvent) => {
    e.preventDefault();
    if (!photos.front || !photos.left || !photos.right) {
      setPhotoError(
        'Please upload all 3 pictures from different angles (Front, Left, and Right) before adding the team member.'
      );
      return;
    }

    addTeamMember({
      ...form,
      photos: {
        front: photos.front,
        left: photos.left,
        right: photos.right,
      },
    });
    resetModal();
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl bg-white border border-slate-200 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <h2 className="text-sm font-bold text-[#0B3B60]">
            Workspace Team Members ({teamMembers.length})
          </h2>
        </div>

        <button
          type="button"
          onClick={() => setAddOpen(true)}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#0B3B60] hover:bg-[#082C48] text-white text-xs font-semibold self-start sm:self-auto transition-colors"
        >
          <UserPlus className="w-4 h-4" />
          <span>Add Team Member</span>
        </button>
      </div>

      <div className="rounded-xl bg-white border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-[#F8FAFC] border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <th className="py-3 px-5">Member</th>
                <th className="py-3 px-5">Role</th>
                <th className="py-3 px-5">Location Scope</th>
                <th className="py-3 px-5">Reference Angles</th>
                <th className="py-3 px-5">Status</th>
                <th className="py-3 px-5">Last Seen</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {teamMembers.map((member) => (
                <tr key={member.id} className="hover:bg-slate-50/70">
                  <td className="py-3.5 px-5">
                    <p className="font-semibold text-[#0B3B60]">{member.name}</p>
                    <p className="text-[11px] text-slate-500 flex items-center gap-1 mt-0.5">
                      <Mail className="w-3 h-3" /> {member.email}
                    </p>
                  </td>
                  <td className="py-3.5 px-5">
                    <span className="inline-flex items-center gap-1 font-medium text-[#0B3B60]">
                      <Shield className="w-3.5 h-3.5 text-[#1A6B8E]" />
                      {member.role}
                    </span>
                  </td>
                  <td className="py-3.5 px-5 text-slate-600">{member.locationAccess}</td>
                  <td className="py-3.5 px-5">
                    {member.photos ? (
                      <div className="flex items-center gap-2">
                        <div className="flex -space-x-1.5">
                          <img
                            src={member.photos.front}
                            alt={`${member.name} front`}
                            className="w-6 h-6 rounded-full object-cover ring-2 ring-white border border-slate-200"
                          />
                          <img
                            src={member.photos.left}
                            alt={`${member.name} left`}
                            className="w-6 h-6 rounded-full object-cover ring-2 ring-white border border-slate-200"
                          />
                          <img
                            src={member.photos.right}
                            alt={`${member.name} right`}
                            className="w-6 h-6 rounded-full object-cover ring-2 ring-white border border-slate-200"
                          />
                        </div>
                        <button
                          type="button"
                          onClick={() => setPreviewMember(member)}
                          className="inline-flex items-center gap-1 text-[11px] font-medium text-[#1A6B8E] hover:underline"
                        >
                          <Eye className="w-3 h-3" />
                          <span>3/3 Angles</span>
                        </button>
                      </div>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                        <Camera className="w-3 h-3 text-slate-400" />
                        Not Enrolled
                      </span>
                    )}
                  </td>
                  <td className="py-3.5 px-5">
                    <span
                      className={`inline-flex rounded-md px-2.5 py-0.5 text-[11px] font-semibold border ${
                        member.status === 'Active'
                          ? 'bg-emerald-50 text-[#2E8B57] border-emerald-200'
                          : 'bg-amber-50 text-amber-800 border-amber-200'
                      }`}
                    >
                      {member.status}
                    </span>
                  </td>
                  <td className="py-3.5 px-5 text-slate-500">{member.lastSeen}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add Team Member Modal with 3-Angle Photo Upload */}
      <Modal
        open={addOpen}
        onClose={resetModal}
        title="Add Team Member"
        subtitle="Add staff profile and upload 3 reference pictures from different angles for your BillGuard AI workspace."
        maxWidthClass="max-w-xl"
      >
        <form onSubmit={handleAddMember} className="space-y-4">
          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
              <input
                type="text"
                required
                placeholder="e.g. Vikram Sharma"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 focus:border-[#0B3B60] outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Email Address
              </label>
              <input
                type="email"
                required
                placeholder="vikram@company.in"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 focus:border-[#0B3B60] outline-none"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Role</label>
              <select
                value={form.role}
                onChange={(e) =>
                  setForm({ ...form, role: e.target.value as TeamMember['role'] })
                }
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 bg-white outline-none"
              >
                <option value="Operations Manager">Operations Manager</option>
                <option value="Store Analyst">Store Analyst</option>
                <option value="IT Integrator">IT Integrator</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Location Access
              </label>
              <select
                value={form.locationAccess}
                onChange={(e) => setForm({ ...form, locationAccess: e.target.value })}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 bg-white outline-none"
              >
                <option value="All Locations">All Locations</option>
                {locations.map((l) => (
                  <option key={l.id} value={l.name}>
                    {l.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* 3-Angle Photo Upload Section */}
          <div className="pt-2 border-t border-slate-200 space-y-2.5">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-xs font-semibold text-[#0B3B60]">
                  Upload 3 Pictures from Different Angles <span className="text-rose-600">*</span>
                </p>
                <p className="text-[11px] text-slate-500">
                  Required to distinguish staff members from counted visitors (encrypted in workspace database).
                </p>
              </div>
              <span
                className={`inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded border ${
                  uploadedCount === 3
                    ? 'bg-emerald-50 text-[#2E8B57] border-emerald-200'
                    : 'bg-slate-100 text-slate-700 border-slate-200'
                }`}
              >
                {uploadedCount === 3 && <CheckCircle2 className="w-3 h-3" />}
                {uploadedCount} / 3 Uploaded
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              {ANGLE_SLOTS.map((slot) => {
                const imgUrl = photos[slot.key];
                return (
                  <div
                    key={slot.key}
                    className={`rounded-lg border p-2.5 flex flex-col items-center justify-between text-center transition-colors ${
                      imgUrl
                        ? 'border-[#2E8B57]/60 bg-emerald-50/30'
                        : 'border-dashed border-slate-300 bg-[#F8FAFC] hover:border-[#1A6B8E]'
                    }`}
                  >
                    {imgUrl ? (
                      <div className="w-full space-y-2">
                        <div className="relative w-full h-24 rounded-md overflow-hidden border border-slate-200 bg-white">
                          <img
                            src={imgUrl}
                            alt={slot.label}
                            className="w-full h-full object-cover"
                          />
                          <button
                            type="button"
                            onClick={() => handleRemovePhoto(slot.key)}
                            className="absolute top-1 right-1 p-1 rounded-full bg-white/90 text-slate-700 hover:text-rose-600 shadow-xs"
                            title={`Remove ${slot.label}`}
                            aria-label={`Remove ${slot.label}`}
                          >
                            <X className="w-3 h-3" />
                          </button>
                        </div>
                        <p className="text-[11px] font-semibold text-[#0B3B60]">{slot.label}</p>
                      </div>
                    ) : (
                      <label className="w-full h-full min-h-[116px] flex flex-col items-center justify-center cursor-pointer py-2 px-1">
                        <div className="w-8 h-8 rounded-full bg-white border border-slate-200 text-[#1A6B8E] flex items-center justify-center mb-2">
                          <Upload className="w-4 h-4" />
                        </div>
                        <span className="text-xs font-semibold text-[#0B3B60]">{slot.label}</span>
                        <span className="text-[10px] text-slate-500 mt-0.5">{slot.hint}</span>
                        <span className="mt-2 text-[10px] font-medium text-[#1A6B8E] underline">
                          Choose photo
                        </span>
                        <input
                          type="file"
                          accept="image/*"
                          className="hidden"
                          onChange={(e) => {
                            const file = e.target.files?.[0] || null;
                            handlePhotoUpload(slot.key, file);
                            e.target.value = '';
                          }}
                        />
                      </label>
                    )}
                  </div>
                );
              })}
            </div>

            {photoError && (
              <div className="rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 flex items-start gap-2 text-xs text-rose-800">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                <span>{photoError}</span>
              </div>
            )}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={resetModal}
              className="px-4 py-2 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 rounded-lg bg-[#0B3B60] hover:bg-[#082C48] text-white text-xs font-semibold transition-colors"
            >
              Add Team Member
            </button>
          </div>
        </form>
      </Modal>

      {/* Photo Angles Inspection Modal */}
      <Modal
        open={Boolean(previewMember)}
        onClose={() => setPreviewMember(null)}
        title={`Enrolled Angle Pictures — ${previewMember?.name || ''}`}
        subtitle="3-angle reference photos attached to this team member profile"
        maxWidthClass="max-w-xl"
      >
        {previewMember?.photos && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            {ANGLE_SLOTS.map((slot) => (
              <div key={slot.key} className="space-y-1.5">
                <div className="aspect-square rounded-lg overflow-hidden border border-slate-200 bg-slate-50">
                  <img
                    src={previewMember.photos![slot.key]}
                    alt={`${previewMember.name} ${slot.label}`}
                    className="w-full h-full object-cover"
                  />
                </div>
                <p className="text-xs font-semibold text-center text-[#0B3B60]">{slot.label}</p>
              </div>
            ))}
          </div>
        )}
      </Modal>
    </div>
  );
}
