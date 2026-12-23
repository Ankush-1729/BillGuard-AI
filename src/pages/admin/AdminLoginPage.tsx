import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeft, KeyRound, Lock, ShieldCheck, Wrench } from 'lucide-react';
import { BrandLogo } from '../../components/common/BrandLogo';
import { adminApi } from '../../services/adminApi';

export function AdminLoginPage() {
  const navigate = useNavigate();
  const [mode, setMode] = useState<'super_admin' | 'admin_tech'>('super_admin');
  const [email, setEmail] = useState('admin@billguard.ai');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleModeSwitch = (nextMode: 'super_admin' | 'admin_tech') => {
    setMode(nextMode);
    setError(null);
    setEmail(nextMode === 'super_admin' ? 'admin@billguard.ai' : 'tech@billguard.ai');
    setPassword('');
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const profile = await adminApi.login(email, password, mode);
      navigate(profile.portal === 'admin_tech' ? '/admin/projects' : '/admin/dashboard', { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in.');
    } finally {
      setLoading(false);
    }
  };

  const handleDemoOwnerLogin = async () => {
    setLoading(true);
    setError(null);
    try {
      await adminApi.demoLogin();
      navigate('/admin/dashboard', { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Demo admin sign-in failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0B3B60] flex flex-col justify-center py-12 px-4 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md">
        <div className="flex justify-center mb-6">
          <BrandLogo variant="dark" size="md" showTagline />
        </div>
        <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden">
          <div className="px-6 pt-6 pb-4 border-b border-slate-100 bg-slate-50/70">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-[#0B3B60]/10 text-[#0B3B60] px-3 py-1 text-xs font-semibold mb-2">
              <ShieldCheck className="w-3.5 h-3.5" />
              Restricted Platform Administration
            </div>
            <h1 className="text-xl font-bold text-[#0B3B60]">
              {mode === 'super_admin' ? 'Super Admin Sign In' : 'Technical Team Sign In'}
            </h1>
            <p className="text-xs text-slate-500 mt-1">
              Separate authentication from customer workspaces. Ordinary customer tokens are rejected at the API level.
            </p>
          </div>

          <div className="px-6 pt-4">
            <div className="grid grid-cols-2 gap-2 p-1 rounded-xl bg-slate-100">
              <button
                type="button"
                onClick={() => handleModeSwitch('super_admin')}
                className={`flex items-center justify-center gap-1.5 py-2 rounded-lg text-xs font-semibold transition-all ${
                  mode === 'super_admin' ? 'bg-white text-[#0B3B60] shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <ShieldCheck className="w-3.5 h-3.5" />
                Super Admin
              </button>
              <button
                type="button"
                onClick={() => handleModeSwitch('admin_tech')}
                className={`flex items-center justify-center gap-1.5 py-2 rounded-lg text-xs font-semibold transition-all ${
                  mode === 'admin_tech' ? 'bg-white text-[#0B3B60] shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Wrench className="w-3.5 h-3.5" />
                Technical Team
              </button>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="p-6 space-y-4">
            {error && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700">
                {error}
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Platform Email
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm text-slate-900 focus:border-[#1A6B8E] focus:outline-none focus:ring-2 focus:ring-[#1A6B8E]/20"
                placeholder="admin@billguard.ai"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 pl-10 pr-3.5 py-2.5 text-sm text-slate-900 focus:border-[#1A6B8E] focus:outline-none focus:ring-2 focus:ring-[#1A6B8E]/20"
                  placeholder="Enter admin password"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-xl bg-[#0B3B60] hover:bg-[#134E7A] text-white font-semibold py-2.5 text-sm transition-colors disabled:opacity-60"
            >
              {loading
                ? 'Authenticating...'
                : mode === 'super_admin'
                ? 'Sign In to Super Admin Portal'
                : 'Sign In to Assigned Projects'}
            </button>

            {mode === 'super_admin' && (
              <button
                type="button"
                onClick={handleDemoOwnerLogin}
                disabled={loading}
                className="w-full inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 font-semibold py-2.5 text-xs transition-colors"
              >
                <KeyRound className="w-3.5 h-3.5 text-[#1A6B8E]" />
                Quick Local Super Admin Demo Login
              </button>
            )}

            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 text-[11px] text-slate-600 space-y-1">
              <div className="font-semibold text-slate-700">Local Seeded Credentials (Dev Only):</div>
              <div>Super Admin: <code>admin@billguard.ai</code> / <code>SuperAdmin@2026</code></div>
              <div>Scoped Tech Engineer: <code>tech@billguard.ai</code> / <code>TechPass@2026</code></div>
            </div>

            <div className="pt-2 flex items-center justify-between text-xs text-slate-500">
              <Link to="/login" className="inline-flex items-center gap-1 hover:text-[#0B3B60] font-medium">
                <ArrowLeft className="w-3.5 h-3.5" />
                Customer Portal Login
              </Link>
              <Link to="/" className="hover:text-[#0B3B60] font-medium">
                Public Website
              </Link>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
