import { Camera, CreditCard, Activity, Users, Radio, ShieldCheck } from 'lucide-react';

export function HeroDashboardMockup() {
  return (
    <div className="rounded-xl bg-white border border-slate-200 shadow-[0_12px_36px_rgba(11,59,96,0.08)] overflow-hidden">
      {/* Window chrome */}
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-slate-200 bg-[#F8FAFC]">
        <div className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full bg-slate-300" />
          <span className="w-2.5 h-2.5 rounded-full bg-slate-300" />
          <span className="w-2.5 h-2.5 rounded-full bg-slate-300" />
          <span className="ml-2 text-[11px] font-mono text-slate-500">
            app.billguard.ai/dashboard/monitoring
          </span>
        </div>
        <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 border border-emerald-200 px-2 py-0.5 text-[10px] font-medium text-emerald-700">
          <Radio className="w-3 h-3" />
          Real-Time Platform
        </span>
      </div>

      {/* System Architecture Overview */}
      <div className="p-4 sm:p-5 space-y-4 bg-[#F8FAFC]">
        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-lg bg-white border border-slate-200 p-3.5">
            <div className="flex items-center justify-between text-slate-500 text-[11px] font-medium">
              <span>Edge AI Vision</span>
              <Camera className="w-3.5 h-3.5 text-[#1A6B8E]" />
            </div>
            <p className="mt-1.5 text-sm font-bold text-[#0B3B60]">YOLOv8n + Line Tracking</p>
            <p className="mt-0.5 text-[11px] text-slate-500">Bidirectional entry/exit counting</p>
          </div>

          <div className="rounded-lg bg-white border border-slate-200 p-3.5">
            <div className="flex items-center justify-between text-slate-500 text-[11px] font-medium">
              <span>Live Streaming</span>
              <Activity className="w-3.5 h-3.5 text-[#2E8B57]" />
            </div>
            <p className="mt-1.5 text-sm font-bold text-[#0B3B60]">Authenticated WebSocket</p>
            <p className="mt-0.5 text-[11px] text-slate-500">WebRTC-ready &amp; low-latency</p>
          </div>

          <div className="rounded-lg bg-white border border-slate-200 p-3.5">
            <div className="flex items-center justify-between text-slate-500 text-[11px] font-medium">
              <span>Occupancy Engine</span>
              <Users className="w-3.5 h-3.5 text-[#0B3B60]" />
            </div>
            <p className="mt-1.5 text-sm font-bold text-[#0B3B60]">Server-Reconciled</p>
            <p className="mt-0.5 text-[11px] text-slate-500">Deduplicated DB event ledger</p>
          </div>

          <div className="rounded-lg bg-white border border-slate-200 p-3.5">
            <div className="flex items-center justify-between text-slate-500 text-[11px] font-medium">
              <span>POS Reconciliation</span>
              <CreditCard className="w-3.5 h-3.5 text-[#2E8B57]" />
            </div>
            <p className="mt-1.5 text-sm font-bold text-[#0B3B60]">Multi-Terminal Sync</p>
            <p className="mt-0.5 text-[11px] text-slate-500">Webhook &amp; API correlation</p>
          </div>
        </div>

        <div className="rounded-lg bg-white border border-slate-200 p-4 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[#0B3B60] text-white flex items-center justify-center shrink-0">
              <ShieldCheck className="w-4 h-4" />
            </div>
            <div>
              <p className="text-xs font-semibold text-[#0B3B60]">Zero Fake Analytics</p>
              <p className="text-[11px] text-slate-500">
                Sign in to view live camera feeds, occupancy, and database reports for your locations.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
