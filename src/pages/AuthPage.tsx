import React, { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Lock, Mail, User, Building2, AlertCircle, Clock } from 'lucide-react';
import { BrandLogo } from '../components/common/BrandLogo';
import { Modal } from '../components/common/Modal';
import { useAppContext } from '../context/AppContext';
import { ApiError, backendApi } from '../services/apiClient';

export function AuthPage({ mode }: { mode: 'login' | 'signup' }) {
  const { loginWithApi, registerWithApi } = useAppContext();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const initialPlan = searchParams.get('plan') || 'Starter';
  const [name, setName] = useState('');
  const [company, setCompany] = useState('');
  const [planName, setPlanName] = useState(initialPlan);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [pendingInfo, setPendingInfo] = useState<{
    message: string;
    plan: string;
    email: string;
  } | null>(null);

  // Forgot / Reset password modal state
  const [resetOpen, setResetOpen] = useState(false);
  const [resetEmail, setResetEmail] = useState('');
  const [resetToken, setResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [resetStep, setResetStep] = useState<'request' | 'confirm' | 'done'>('request');
  const [resetMsg, setResetMsg] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setPendingInfo(null);
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await loginWithApi(email, password);
        navigate('/dashboard');
      } else {
        const res = await registerWithApi({
          fullName: name,
          email,
          password,
          companyName: company,
          planName,
        });
        if (res.requiresApproval) {
          setPendingInfo({
            message:
              res.message ||
              'Your workspace and subscription request are pending Super Admin approval. You can view the homepage until approved.',
            plan: planName,
            email,
          });
          return;
        }
        navigate('/dashboard');
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg('Unable to reach FastAPI server on port 8000. Start the backend and try again.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleForgotSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setResetMsg(null);
    try {
      const res = await backendApi.forgotPassword(resetEmail);
      if (res.dev_reset_token) {
        setResetToken(res.dev_reset_token);
      }
      setResetMsg(res.message);
      setResetStep('confirm');
    } catch (err) {
      setResetMsg(
        err instanceof ApiError
          ? err.message
          : 'Start the FastAPI backend on port 8000 to use password reset.'
      );
    }
  };

  const handleResetConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setResetMsg(null);
    try {
      const res = await backendApi.resetPassword(resetToken, newPassword);
      setResetMsg(res.message);
      setResetStep('done');
    } catch (err) {
      setResetMsg(err instanceof ApiError ? err.message : 'Unable to reset password.');
    }
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-[#F8FAFC]">
      {/* Left Brand Panel */}
      <div className="hidden lg:flex flex-col justify-between bg-[#0B3B60] text-white p-12 border-r border-[#082C48]">
        <div>
          <Link to="/">
            <BrandLogo variant="dark" mode="full" size="md" />
          </Link>
        </div>

        <div className="max-w-md space-y-6">
          <span className="inline-flex items-center rounded-md bg-white/10 border border-white/15 px-3 py-1 text-xs font-medium text-slate-100">
            Unified Visitor &amp; POS Intelligence
          </span>
          <h1 className="text-3xl font-bold tracking-tight leading-tight">
            One Platform. Every Visitor. Every Sale. Smarter Decisions.
          </h1>
          <p className="text-slate-200 text-sm leading-relaxed">
            Access your centralized multi-location command center combining AI camera footfall telemetry with dual POS revenue analytics.
          </p>
          <ul className="space-y-3 text-sm text-slate-100">
            {[
              'Real-time & historical visitor counting across entrances',
              'Dual POS terminal revenue & transaction reconciliation',
              'Multi-tenant FastAPI & PostgreSQL backend with JWT security',
            ].map((item) => (
              <li key={item} className="flex items-start gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-300 mt-0.5 shrink-0" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="text-xs text-slate-300 flex items-center justify-between">
          <span>© 2026 BillGuard AI</span>
          <span>Multi-Tenant SaaS</span>
        </div>
      </div>

      {/* Right Auth Form */}
      <div className="flex flex-col justify-center items-center px-4 py-10 sm:px-8">
        <div className="w-full max-w-md">
          <div className="lg:hidden mb-8 flex justify-center">
            <Link to="/">
              <BrandLogo variant="light" mode="full" size="md" />
            </Link>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-6 sm:p-8 shadow-[0_1px_3px_rgba(11,59,96,0.05)]">
            <div className="mb-6">
              <h2 className="text-2xl font-bold text-[#0B3B60]">
                {mode === 'login' ? 'Sign in to BillGuard AI' : 'Create your workspace'}
              </h2>
              <p className="text-sm text-slate-500 mt-1">
                {mode === 'login'
                  ? 'Enter your credentials to open your live workspace.'
                  : 'Register a new multi-tenant workspace for your locations.'}
              </p>
            </div>

            {errorMsg && (
              <div className="mb-4 rounded-lg bg-rose-50 border border-rose-200 px-3 py-2 flex items-start gap-2 text-xs text-rose-800">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                <span>{errorMsg}</span>
              </div>
            )}

            {pendingInfo ? (
              <div className="space-y-4">
                <div className="rounded-xl bg-amber-50 border border-amber-200 p-4 space-y-2">
                  <div className="flex items-center gap-2 text-amber-900 font-bold text-sm">
                    <Clock className="w-4 h-4 text-amber-700 shrink-0" />
                    <span>Pending Super Admin Approval</span>
                  </div>
                  <p className="text-xs text-amber-900 leading-relaxed">{pendingInfo.message}</p>
                  <p className="text-[11px] text-amber-800">
                    Account: <strong className="font-mono">{pendingInfo.email}</strong> • Requested Plan:{' '}
                    <strong>{pendingInfo.plan}</strong>
                  </p>
                </div>
                <p className="text-xs text-slate-600">
                  Only approved customers with an active subscription can access the BillGuard dashboard. Until then, only the homepage is available.
                </p>
                <div className="flex flex-col sm:flex-row gap-2">
                  <Link
                    to="/"
                    className="flex-1 inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-[#0B3B60] hover:bg-[#082C48] text-white text-xs font-semibold"
                  >
                    <span>Return to Homepage</span>
                    <ArrowRight className="w-4 h-4" />
                  </Link>
                  <Link
                    to="/login"
                    className="inline-flex items-center justify-center py-2.5 px-4 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    Sign In Later
                  </Link>
                </div>
              </div>
            ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === 'signup' && (
                <>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                      Full Name
                    </label>
                    <div className="relative">
                      <User className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        required
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        className="w-full pl-9 pr-3 py-2.5 text-sm rounded-lg border border-slate-200 focus:border-[#0B3B60] outline-none"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                      Business / Organization
                    </label>
                    <div className="relative">
                      <Building2 className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        required
                        value={company}
                        onChange={(e) => setCompany(e.target.value)}
                        className="w-full pl-9 pr-3 py-2.5 text-sm rounded-lg border border-slate-200 focus:border-[#0B3B60] outline-none"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                      Subscription Plan (Activated Upon Super Admin Approval)
                    </label>
                    <select
                      value={planName}
                      onChange={(e) => setPlanName(e.target.value)}
                      className="w-full px-3 py-2.5 text-sm rounded-lg border border-slate-200 bg-white focus:border-[#0B3B60] outline-none"
                    >
                      <option value="Starter">Starter — ₹1,000/month</option>
                      <option value="Growth Multi-Site">Growth Multi-Site — ₹14,999/month</option>
                      <option value="Enterprise">Enterprise — ₹39,999/month</option>
                    </select>
                  </div>
                </>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Work Email
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full pl-9 pr-3 py-2.5 text-sm rounded-lg border border-slate-200 focus:border-[#0B3B60] outline-none"
                  />
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-xs font-semibold text-slate-700">
                    Password
                  </label>
                  {mode === 'login' && (
                    <button
                      type="button"
                      onClick={() => {
                        setResetStep('request');
                        setResetMsg(null);
                        setResetOpen(true);
                      }}
                      className="text-[11px] font-medium text-[#1A6B8E] hover:underline"
                    >
                      Forgot password?
                    </button>
                  )}
                </div>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="password"
                    required
                    minLength={8}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full pl-9 pr-3 py-2.5 text-sm rounded-lg border border-slate-200 focus:border-[#0B3B60] outline-none"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-[#0B3B60] hover:bg-[#082C48] disabled:opacity-60 text-white text-sm font-medium transition-colors"
              >
                <span>
                  {submitting
                    ? 'Connecting...'
                    : mode === 'login'
                    ? 'Sign In to Dashboard'
                    : 'Create Workspace'}
                </span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>
            )}

            <p className="mt-6 text-center text-xs text-slate-500">
              {mode === 'login' ? (
                <>
                  New to BillGuard AI?{' '}
                  <Link to="/get-started" className="text-[#1A6B8E] font-medium hover:underline">
                    Get Started
                  </Link>
                </>
              ) : (
                <>
                  Already have a workspace?{' '}
                  <Link to="/login" className="text-[#1A6B8E] font-medium hover:underline">
                    Sign in
                  </Link>
                </>
              )}
            </p>
          </div>

          <div className="mt-4 text-center">
            <Link to="/" className="text-xs font-medium text-slate-500 hover:text-[#0B3B60]">
              ← Back to BillGuard AI Homepage
            </Link>
          </div>
        </div>
      </div>

      {/* Forgot / Reset Password Modal */}
      <Modal
        open={resetOpen}
        onClose={() => setResetOpen(false)}
        title="Reset Account Password"
        subtitle="Secured via SHA-256 reset token hashing in FastAPI."
      >
        {resetStep === 'request' && (
          <form onSubmit={handleForgotSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Account Email
              </label>
              <input
                type="email"
                required
                placeholder="you@company.com"
                value={resetEmail}
                onChange={(e) => setResetEmail(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 outline-none"
              />
            </div>
            {resetMsg && <p className="text-xs text-slate-600">{resetMsg}</p>}
            <button
              type="submit"
              className="w-full py-2 rounded-lg bg-[#0B3B60] text-white text-xs font-semibold"
            >
              Request Reset Token
            </button>
          </form>
        )}

        {resetStep === 'confirm' && (
          <form onSubmit={handleResetConfirm} className="space-y-4">
            {resetMsg && (
              <p className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 p-2.5 rounded-lg">
                {resetMsg}
              </p>
            )}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Reset Token (auto-filled in development mode)
              </label>
              <input
                type="text"
                required
                value={resetToken}
                onChange={(e) => setResetToken(e.target.value)}
                className="w-full px-3 py-2 text-xs font-mono rounded-lg border border-slate-200 outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                New Password (min 8 chars)
              </label>
              <input
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 outline-none"
              />
            </div>
            <button
              type="submit"
              className="w-full py-2 rounded-lg bg-[#0B3B60] text-white text-xs font-semibold"
            >
              Confirm New Password
            </button>
          </form>
        )}

        {resetStep === 'done' && (
          <div className="space-y-3 text-center py-2">
            <CheckCircle2 className="w-8 h-8 text-[#2E8B57] mx-auto" />
            <p className="text-sm font-semibold text-[#0B3B60]">{resetMsg}</p>
            <button
              type="button"
              onClick={() => setResetOpen(false)}
              className="px-4 py-2 rounded-lg bg-[#0B3B60] text-white text-xs font-semibold"
            >
              Back to Sign In
            </button>
          </div>
        )}
      </Modal>
    </div>
  );
}
