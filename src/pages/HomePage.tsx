import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  BarChart3,
  Building2,
  Bus,
  Camera,
  CheckCircle2,
  CreditCard,
  Database,
  FileBarChart,
  Hotel,
  Layers,
  LayoutDashboard,
  Lock,
  Mail,
  MapPin,
  Phone,
  Server,
  ShieldCheck,
  ShoppingBag,
  Store,
  TrendingUp,
  Users,
  UtensilsCrossed,
  BedDouble,
  AlertCircle,
  Cpu,
} from 'lucide-react';
import { Navbar } from '../components/homepage/Navbar';
import { HeroDashboardMockup } from '../components/homepage/HeroDashboardMockup';
import { BrandLogo } from '../components/common/BrandLogo';
import { Modal } from '../components/common/Modal';

const FEATURES = [
  {
    icon: Users,
    title: 'AI Visitor Counting',
    desc: 'Automated people counting across entrances with directional entry and exit tracking.',
  },
  {
    icon: Activity,
    title: 'Entry and Exit Monitoring',
    desc: 'Measure real-time entries, exits, and active occupancy across floor zones.',
  },
  {
    icon: CreditCard,
    title: 'POS Sales Analytics',
    desc: 'Unify revenue, transaction counts, and average ticket size across two POS terminals.',
  },
  {
    icon: Layers,
    title: 'Combined Business Intelligence',
    desc: 'Correlate footfall peaks directly with POS billing surges in one unified timeline.',
  },
  {
    icon: FileBarChart,
    title: 'Hourly and Daily Reports',
    desc: 'Inspect hourly conversion windows and export daily, weekly, or monthly reports.',
  },
  {
    icon: Cpu,
    title: 'Device Health Monitoring',
    desc: 'Track IP camera streams, POS API sync status, and hardware heartbeat alerts.',
  },
  {
    icon: MapPin,
    title: 'Multi-Location Management',
    desc: 'Compare store, hotel, and dining performance across every branch from one view.',
  },
  {
    icon: LayoutDashboard,
    title: 'Centralized Dashboard',
    desc: 'Role-based executive workspace built for owners, managers, and operations teams.',
  },
];

const INDUSTRIES = [
  {
    icon: Hotel,
    name: 'Hotels',
    metric: 'Lobby & Dining Flow',
    desc: 'Monitor lobby check-in rushes, restaurant capture rates, and front-desk staffing needs.',
  },
  {
    icon: UtensilsCrossed,
    name: 'Restaurants',
    metric: 'Table & Counter Turns',
    desc: 'Compare walk-in guest volume against dine-in and takeaway POS terminals by hour.',
  },
  {
    icon: ShoppingBag,
    name: 'Shopping Malls',
    metric: 'Zone & Wing Footfall',
    desc: 'Measure wing traffic peaks and correlate visitor flow with tenant POS performance.',
  },
  {
    icon: BedDouble,
    name: 'Hostels',
    metric: 'Common Area & Café Sync',
    desc: 'Track shared space occupancy alongside café and front-desk add-on sales.',
  },
  {
    icon: Store,
    name: 'Retail Businesses',
    metric: 'Storefront Conversion',
    desc: 'Turn storefront entries into actionable sales-per-visitor operational benchmarks.',
  },
  {
    icon: Building2,
    name: 'Commercial Buildings',
    metric: 'Lobby & Retail Kiosks',
    desc: 'Monitor building footfall patterns and optimize ground-floor lobby vendor operations.',
  },
  {
    icon: Bus,
    name: 'Buses & Transit Fleets',
    metric: 'Boarding vs Ticket POS',
    desc: 'Count passenger boarding and alighting via onboard door AI cameras and reconcile every trip against conductor e-ticketing POS & UPI farebox terminals to stop ticket leakage.',
    featuredWide: true,
  },
];

export function HomePage() {
  const [demoModalOpen, setDemoModalOpen] = useState(false);
  const [legalModal, setLegalModal] = useState<'privacy' | 'terms' | null>(null);
  const [demoSubmitted, setDemoSubmitted] = useState(false);
  const [demoForm, setDemoForm] = useState({
    name: '',
    email: '',
    company: '',
    industry: 'Retail Store',
    locations: '1–3 Locations',
  });

  const handleDemoSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setDemoSubmitted(true);
  };

  return (
    <div id="home" className="min-h-screen bg-[#F8FAFC] text-[#111827]">
      <Navbar
        onBookDemo={() => {
          setDemoSubmitted(false);
          setDemoModalOpen(true);
        }}
      />

      {/* HERO SECTION */}
      <section className="bg-white border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-14 pb-20 lg:pt-20 lg:pb-24">
          <div className="grid lg:grid-cols-12 gap-12 items-center">
            <div className="lg:col-span-6 space-y-6">
              <div className="inline-flex items-center gap-2 rounded-md bg-slate-100 border border-slate-200 px-3 py-1 text-xs font-medium text-[#0B3B60]">
                <ShieldCheck className="w-3.5 h-3.5 text-[#2E8B57]" />
                <span>One Platform. Every Visitor. Every Sale. Smarter Decisions.</span>
              </div>

              <h1 className="text-4xl sm:text-5xl lg:text-[3.25rem] font-bold tracking-tight leading-[1.08] text-[#0B3B60]">
                Turn Every Visitor Into Business Intelligence.
              </h1>

              <p className="text-base sm:text-lg text-slate-600 leading-relaxed max-w-xl">
                Connect AI cameras and POS systems to understand visitor activity, monitor sales performance, and make smarter business decisions from one powerful dashboard.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Link
                  to="/get-started"
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-[#0B3B60] hover:bg-[#082C48] text-white text-sm font-medium transition-colors"
                >
                  <span>Get Started</span>
                  <ArrowRight className="w-4 h-4" />
                </Link>
                <button
                  type="button"
                  onClick={() => {
                    setDemoSubmitted(false);
                    setDemoModalOpen(true);
                  }}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-white hover:bg-slate-50 border border-slate-300 text-[#0B3B60] text-sm font-medium transition-colors"
                >
                  <span>Book a Demo</span>
                </button>
                <Link
                  to="/login"
                  className="inline-flex items-center gap-1 px-3 py-2 text-sm font-medium text-[#1A6B8E] hover:underline"
                >
                  <span>Sign In to Dashboard</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>

              <div className="pt-5 grid grid-cols-3 gap-6 border-t border-slate-200 max-w-lg">
                <div>
                  <p className="text-sm font-semibold text-[#0B3B60]">Privacy-First Vision</p>
                  <p className="text-xs text-slate-500 mt-0.5">Anonymized Edge Counting</p>
                </div>
                <div>
                  <p className="text-sm font-semibold text-[#0B3B60]">Dual POS Sync</p>
                  <p className="text-xs text-slate-500 mt-0.5">POS 1 &amp; POS 2 Unified</p>
                </div>
                <div>
                  <p className="text-sm font-semibold text-[#0B3B60]">Multi-Site Scale</p>
                  <p className="text-xs text-slate-500 mt-0.5">FastAPI &amp; PostgreSQL Ready</p>
                </div>
              </div>
            </div>

            <div className="lg:col-span-6">
              <HeroDashboardMockup />
            </div>
          </div>
        </div>
      </section>

      {/* PROBLEM & SOLUTION */}
      <section className="py-20 bg-[#F8FAFC] border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl mb-12">
            <span className="text-xs font-semibold uppercase tracking-wider text-[#1A6B8E]">
              Why BillGuard AI
            </span>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-[#0B3B60]">
              Disconnected systems leave revenue and operational blind spots
            </h2>
            <p className="mt-3 text-slate-600">
              Physical businesses generate footfall telemetry in CCTV cameras and billing events in POS terminals—but rarely reconcile how they move together.
            </p>
          </div>

          <div className="grid lg:grid-cols-12 gap-6 items-stretch">
            <div className="lg:col-span-7 grid sm:grid-cols-3 gap-4">
              {[
                {
                  title: 'Unclear Visitor Behaviour',
                  desc: 'Businesses struggle to understand visitor behaviour, peak entry hours, and real occupancy trends.',
                },
                {
                  title: 'Siloed Camera & POS Tools',
                  desc: 'Camera systems and POS systems work separately across different apps, tabs, and vendors.',
                },
                {
                  title: 'Missing Combined Insights',
                  desc: 'Business owners lack combined operational insights to align staffing, promos, and billing integrity.',
                },
              ].map((item, idx) => (
                <div
                  key={item.title}
                  className="rounded-xl border border-slate-200 bg-white p-5 flex flex-col justify-between"
                >
                  <div>
                    <div className="w-8 h-8 rounded-lg bg-amber-50 border border-amber-200 text-amber-700 flex items-center justify-center mb-4">
                      <AlertCircle className="w-4 h-4" />
                    </div>
                    <p className="text-[11px] font-mono font-medium text-slate-400 uppercase">
                      Problem 0{idx + 1}
                    </p>
                    <h3 className="mt-1 text-sm font-semibold text-[#0B3B60]">{item.title}</h3>
                    <p className="mt-2 text-xs text-slate-600 leading-relaxed">{item.desc}</p>
                  </div>
                </div>
              ))}
            </div>

            <div className="lg:col-span-5 rounded-xl bg-[#0B3B60] text-white p-7 flex flex-col justify-between border border-[#082C48]">
              <div>
                <div className="inline-flex items-center gap-1.5 rounded-md bg-white/10 border border-white/15 px-2.5 py-1 text-xs font-medium text-slate-100">
                  <ShieldCheck className="w-3.5 h-3.5 text-emerald-300" />
                  <span>The BillGuard AI Solution</span>
                </div>
                <h3 className="mt-4 text-xl font-semibold leading-snug">
                  Camera intelligence and dual POS sales data in one unified platform.
                </h3>
                <p className="mt-3 text-sm text-slate-200 leading-relaxed">
                  BillGuard AI ingests AI camera visitor telemetry alongside two separate POS feeds to reveal sales per visitor, unbilled rush gaps, peak hours, and multi-location performance at a glance.
                </p>
              </div>

              <div className="mt-6 pt-5 border-t border-white/15 grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-lg bg-white/[0.08] border border-white/10 p-3">
                  <p className="text-slate-300">Camera Stream</p>
                  <p className="font-semibold text-white mt-0.5">Entries, Exits &amp; Peaks</p>
                </div>
                <div className="rounded-lg bg-white/[0.08] border border-white/10 p-3">
                  <p className="text-slate-300">POS 1 + POS 2</p>
                  <p className="font-semibold text-white mt-0.5">Unified Revenue Sync</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* HOW IT WORKS */}
      <section className="py-20 bg-white border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl mb-12">
            <span className="text-xs font-semibold uppercase tracking-wider text-[#1A6B8E]">
              How It Works
            </span>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-[#0B3B60]">
              From hardware signals to executive clarity in three steps
            </h2>
          </div>

          <div className="grid md:grid-cols-3 gap-6">
            {[
              {
                step: '01',
                icon: Camera,
                title: 'Connect AI Camera',
                desc: 'Link your IP or RTSP entrance camera to capture anonymous visitor counts, entries, exits, and occupancy.',
              },
              {
                step: '02',
                icon: CreditCard,
                title: 'Integrate POS Systems',
                desc: 'Connect POS Terminal 1 and POS Terminal 2 via webhook or API to stream orders and payment amounts.',
              },
              {
                step: '03',
                icon: BarChart3,
                title: 'Analyze Business Performance',
                desc: 'Compare visitor flow against POS revenue by hour, monitor device health, and export actionable reports.',
              },
            ].map((item) => (
              <div
                key={item.step}
                className="rounded-xl bg-[#F8FAFC] border border-slate-200 p-6"
              >
                <div className="flex items-center justify-between mb-5">
                  <div className="w-10 h-10 rounded-lg bg-white border border-slate-200 text-[#0B3B60] flex items-center justify-center">
                    <item.icon className="w-5 h-5" />
                  </div>
                  <span className="font-mono text-xs font-semibold text-slate-400">
                    STEP {item.step}
                  </span>
                </div>
                <h3 className="text-base font-semibold text-[#0B3B60]">{item.title}</h3>
                <p className="mt-2 text-sm text-slate-600 leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* FEATURES SECTION */}
      <section id="features" className="py-20 bg-[#F8FAFC] border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-12">
            <div className="max-w-2xl">
              <span className="text-xs font-semibold uppercase tracking-wider text-[#1A6B8E]">
                Platform Capabilities
              </span>
              <h2 className="mt-2 text-3xl font-bold tracking-tight text-[#0B3B60]">
                Enterprise analytics engineered for physical venues
              </h2>
            </div>
            <Link
              to="/dashboard"
              className="inline-flex items-center gap-1.5 text-sm font-medium text-[#1A6B8E] hover:underline"
            >
              <span>Inspect all features in Demo Dashboard</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {FEATURES.map((feat) => (
              <div
                key={feat.title}
                className="rounded-xl border border-slate-200 bg-white p-5 hover:border-slate-300 transition-colors"
              >
                <div className="w-9 h-9 rounded-lg bg-slate-100 text-[#0B3B60] flex items-center justify-center mb-4">
                  <feat.icon className="w-4 h-4" />
                </div>
                <h3 className="text-sm font-semibold text-[#0B3B60]">{feat.title}</h3>
                <p className="mt-1.5 text-xs text-slate-600 leading-relaxed">{feat.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* INDUSTRY SOLUTIONS */}
      <section id="solutions" className="py-20 bg-white border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl mb-12">
            <span className="text-xs font-semibold uppercase tracking-wider text-[#1A6B8E]">
              Industry Solutions
            </span>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-[#0B3B60]">
              Tailored intelligence across hospitality, retail &amp; commercial spaces
            </h2>
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
            {INDUSTRIES.map((ind) => (
              <div
                key={ind.name}
                className={`rounded-xl bg-[#F8FAFC] border border-slate-200 p-6 flex flex-col justify-between ${
                  'featuredWide' in ind && ind.featuredWide ? 'sm:col-span-2 lg:col-span-3' : ''
                }`}
              >
                <div>
                  <div className="flex items-center justify-between mb-4">
                    <div className="w-10 h-10 rounded-lg bg-white border border-slate-200 text-[#0B3B60] flex items-center justify-center">
                      <ind.icon className="w-5 h-5" />
                    </div>
                    <span className="text-[11px] font-medium px-2.5 py-0.5 rounded-md bg-white border border-slate-200 text-slate-600">
                      {ind.metric}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-[#0B3B60]">{ind.name}</h3>
                  <p className="mt-2 text-sm text-slate-600 leading-relaxed">{ind.desc}</p>
                </div>
                <div className="mt-5 pt-4 border-t border-slate-200/80 flex items-center justify-between text-xs font-medium text-slate-600">
                  <span>Supports AI Cam + Dual POS</span>
                  <Link to="/get-started" className="text-[#1A6B8E] hover:underline">
                    Explore →
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* TECHNICAL ARCHITECTURE & SECURITY READINESS (For Technical & State-Level Evaluation) */}
      <section id="architecture" className="py-20 bg-[#F8FAFC] border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl mb-12">
            <span className="text-xs font-semibold uppercase tracking-wider text-[#2E8B57]">
              System Architecture &amp; Privacy
            </span>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-[#0B3B60]">
              Built for privacy-first counting, hardware flexibility, and scale
            </h2>
            <p className="mt-3 text-sm text-slate-600">
              Engineered to connect existing IP cameras and dual POS terminals to a modular FastAPI and PostgreSQL analytics backend without storing personal biometric video.
            </p>
          </div>

          <div className="grid md:grid-cols-4 gap-4 mb-8">
            {[
              {
                icon: Camera,
                tag: 'Layer 01 • Edge Vision',
                title: 'RTSP / ONVIF Camera Node',
                desc: 'Processes entrance crossings into anonymized entry/exit counts—no facial recognition or personal PII stored.',
              },
              {
                icon: CreditCard,
                tag: 'Layer 02 • Billing Feeds',
                title: 'Dual POS Connectors',
                desc: 'Ingests checkout events independently from POS 1 and POS 2 via signed webhooks or REST polling.',
              },
              {
                icon: Server,
                tag: 'Layer 03 • API & Storage',
                title: 'FastAPI + PostgreSQL Core',
                desc: 'Normalizes time-series visitor counts and transaction ledgers per location with role-based isolation.',
              },
              {
                icon: Database,
                tag: 'Layer 04 • Intelligence',
                title: 'Reconciliation Engine',
                desc: 'Computes sales per visitor, hourly concurrency peaks, and exportable audit-ready CSV/PDF reports.',
              },
            ].map((layer) => (
              <div
                key={layer.title}
                className="rounded-xl bg-white border border-slate-200 p-5 flex flex-col justify-between"
              >
                <div>
                  <span className="text-[10px] font-mono font-semibold uppercase tracking-wider text-[#1A6B8E]">
                    {layer.tag}
                  </span>
                  <div className="mt-3 w-9 h-9 rounded-lg bg-[#F8FAFC] border border-slate-200 text-[#0B3B60] flex items-center justify-center">
                    <layer.icon className="w-4 h-4" />
                  </div>
                  <h3 className="mt-3 text-sm font-semibold text-[#0B3B60]">{layer.title}</h3>
                  <p className="mt-1.5 text-xs text-slate-600 leading-relaxed">{layer.desc}</p>
                </div>
              </div>
            ))}
          </div>

          <div className="rounded-xl bg-white border border-slate-200 p-5 flex flex-wrap items-center justify-between gap-4 text-xs text-slate-600">
            <div className="flex items-center gap-2.5">
              <Lock className="w-4 h-4 text-[#2E8B57] shrink-0" />
              <span>
                <strong className="text-[#0B3B60]">Governance &amp; Transparency:</strong> Hardware device states clearly distinguish <span className="font-semibold text-amber-800">Demo / Not Connected</span> profiles from live RTSP/POS production connections.
              </span>
            </div>
            <Link
              to="/dashboard/devices"
              className="font-semibold text-[#1A6B8E] hover:underline shrink-0"
            >
              Inspect Device Registry →
            </Link>
          </div>
        </div>
      </section>

      {/* REAL-TIME TELEMETRY ARCHITECTURE */}
      <section className="py-20 bg-white border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl mb-10">
            <span className="text-xs font-semibold uppercase tracking-wider text-[#1A6B8E]">
              Live Database &amp; WebSocket Pipeline
            </span>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-[#0B3B60]">
              Real-time camera telemetry unified with POS sales
            </h2>
            <p className="mt-2 text-sm text-slate-600">
              Connect your entrance camera and POS terminals to populate live occupancy, entry/exit logs, and hourly revenue insights directly from your database.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-6 space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#1A6B8E]">01 • Edge Detection</p>
              <h3 className="text-base font-bold text-[#0B3B60]">YOLO Person &amp; Line Tracking</h3>
              <p className="text-xs text-slate-600 leading-relaxed">
                Detects people on your local edge device or laptop webcam, queues events offline during outages, and deduplicates every crossing in FastAPI.
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-6 space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#1A6B8E]">02 • Live Video &amp; WebSockets</p>
              <h3 className="text-base font-bold text-[#0B3B60]">Authenticated Streaming</h3>
              <p className="text-xs text-slate-600 leading-relaxed">
                Streams live annotated video frames over authenticated WebSockets and broadcasts instant occupancy updates to every open browser tab.
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-6 space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-[#1A6B8E]">03 • Combined Insights</p>
              <h3 className="text-base font-bold text-[#0B3B60]">Camera + Multi-POS Analytics</h3>
              <p className="text-xs text-slate-600 leading-relaxed">
                Reconciles real visitor footfall alongside POS checkout totals and exports verified CSV or print-ready reports.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* PRICING SECTION */}
      <section id="pricing" className="py-20 bg-[#F8FAFC] border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl mb-12">
            <span className="text-xs font-semibold uppercase tracking-wider text-[#1A6B8E]">
              Transparent Pricing
            </span>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-[#0B3B60]">
              Plans designed to scale with every location
            </h2>
          </div>

          <div className="grid md:grid-cols-3 gap-6">
            {[
              {
                name: 'Starter',
                price: '₹1,000',
                period: '/month',
                desc: 'For single-site cafés, boutiques, and hostels.',
                features: [
                  '1 Business Location',
                  'Up to 2 AI Cameras',
                  '2 POS Integrations (POS 1 & POS 2)',
                  'Daily & Hourly Reports',
                ],
                featured: false,
              },
              {
                name: 'Growth Multi-Site',
                price: '₹14,999',
                period: '/month',
                desc: 'For growing hospitality groups and multi-store retail.',
                features: [
                  'Up to 5 Business Locations',
                  'Up to 12 AI Cameras',
                  'Dual POS Analytics & CSV/PDF Exports',
                  'Team Roles & Device Health Alerts',
                ],
                featured: true,
              },
              {
                name: 'Enterprise',
                price: 'Custom',
                period: '',
                desc: 'For shopping malls, hotel chains, and commercial towers.',
                features: [
                  'Unlimited Locations & Cameras',
                  'Dedicated FastAPI & PostgreSQL Deployment',
                  'Custom POS & ERP Webhooks',
                  'SLA & Priority Onboarding',
                ],
                featured: false,
              },
            ].map((tier) => (
              <div
                key={tier.name}
                className={`rounded-xl p-7 flex flex-col justify-between border ${
                  tier.featured
                    ? 'bg-[#0B3B60] text-white border-[#082C48]'
                    : 'bg-white text-[#111827] border-slate-200'
                }`}
              >
                <div>
                  <div className="flex items-center justify-between">
                    <h3 className="text-base font-semibold">{tier.name}</h3>
                    {tier.featured && (
                      <span className="text-[11px] font-medium px-2 py-0.5 rounded bg-white/15 text-white">
                        Most Popular
                      </span>
                    )}
                  </div>
                  <div className="mt-4 flex items-baseline gap-1">
                    <span className="text-3xl font-bold tabular-nums">{tier.price}</span>
                    {tier.period && (
                      <span className={tier.featured ? 'text-slate-300 text-sm' : 'text-slate-500 text-sm'}>
                        {tier.period}
                      </span>
                    )}
                  </div>
                  <p className={`mt-2 text-sm ${tier.featured ? 'text-slate-200' : 'text-slate-600'}`}>
                    {tier.desc}
                  </p>
                  <ul className="mt-6 space-y-3 text-sm">
                    {tier.features.map((f) => (
                      <li key={f} className="flex items-center gap-2.5">
                        <CheckCircle2
                          className={`w-4 h-4 shrink-0 ${
                            tier.featured ? 'text-emerald-300' : 'text-[#2E8B57]'
                          }`}
                        />
                        <span>{f}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <Link
                  to={`/get-started?plan=${encodeURIComponent(tier.name)}`}
                  className={`mt-8 w-full text-center py-2.5 px-4 rounded-lg text-sm font-medium transition-colors ${
                    tier.featured
                      ? 'bg-white text-[#0B3B60] hover:bg-slate-100'
                      : 'bg-[#F8FAFC] border border-slate-300 hover:bg-slate-100 text-[#0B3B60]'
                  }`}
                >
                  {tier.name === 'Enterprise' ? 'Request Enterprise Plan' : 'Subscribe & Request Approval'}
                </Link>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ABOUT SECTION WITH FULL OFFICIAL BRAND LOCKUP */}
      <section id="about" className="py-20 bg-white border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 grid lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-6 space-y-4">
            <span className="text-xs font-semibold uppercase tracking-wider text-[#1A6B8E]">
              About BillGuard AI
            </span>
            <h2 className="text-3xl font-bold tracking-tight text-[#0B3B60]">
              Built to unify physical operations with institutional-grade clarity
            </h2>
            <p className="text-slate-600 leading-relaxed">
              BillGuard AI bridges the gap between edge computer vision and point-of-sale billing systems. Designed for hotels, restaurants, malls, hostels, retail stores, commercial buildings, and bus &amp; transit fleets, our architecture pairs an intuitive customer workspace with a modular FastAPI and PostgreSQL ingestion backend.
            </p>
            <div className="pt-2 grid sm:grid-cols-2 gap-4">
              <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-4">
                <TrendingUp className="w-5 h-5 text-[#1A6B8E] mb-2" />
                <h3 className="font-semibold text-[#0B3B60] text-sm">Actionable Correlation</h3>
                <p className="text-xs text-slate-600 mt-1 leading-relaxed">
                  See how footfall drives checkout volume without guessing or stitching spreadsheets.
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] p-4">
                <ShieldCheck className="w-5 h-5 text-[#2E8B57] mb-2" />
                <h3 className="font-semibold text-[#0B3B60] text-sm">Privacy-First Counting</h3>
                <p className="text-xs text-slate-600 mt-1 leading-relaxed">
                  Aggregated entry/exit metrics with transparent separation of demo vs live devices.
                </p>
              </div>
            </div>
          </div>

          <div className="lg:col-span-6 flex justify-center">
            <div className="rounded-2xl border border-slate-200 bg-[#F8FAFC] p-8 sm:p-10 w-full max-w-md flex flex-col items-center text-center">
              <BrandLogo mode="full" size="lg" />
              <p className="mt-5 text-xs text-slate-500 leading-relaxed">
                Unified Visitor Intelligence, Dual POS Reconciliation &amp; Multi-Location Security Analytics.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* FINAL CTA */}
      <section className="py-16 bg-[#0B3B60] text-white">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 text-center space-y-5">
          <h2 className="text-3xl sm:text-4xl font-bold tracking-tight">
            Make Your Business Smarter with BillGuard AI.
          </h2>
          <p className="text-slate-200 max-w-2xl mx-auto text-sm sm:text-base">
            Connect your cameras and POS terminals to your workspace or schedule a guided walkthrough for your locations.
          </p>
          <div className="flex flex-wrap justify-center gap-3 pt-2">
            <button
              type="button"
              onClick={() => {
                setDemoSubmitted(false);
                setDemoModalOpen(true);
              }}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-white hover:bg-slate-100 text-[#0B3B60] text-sm font-semibold transition-colors"
            >
              <span>Request a Demo</span>
              <ArrowRight className="w-4 h-4" />
            </button>
            <Link
              to="/login"
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-white/10 hover:bg-white/15 border border-white/25 text-white text-sm font-medium transition-colors"
            >
              <span>Sign In to Dashboard</span>
            </Link>
          </div>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="bg-white text-slate-600 border-t border-slate-200 py-12">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-8 pb-10 border-b border-slate-200">
            <div className="space-y-3">
              <BrandLogo variant="light" size="md" showTagline />
              <p className="text-xs leading-relaxed text-slate-500">
                One Platform. Every Visitor. Every Sale. Smarter Decisions.
              </p>
            </div>

            <div>
              <h4 className="text-xs font-semibold text-[#0B3B60] uppercase tracking-wider mb-3">
                Product
              </h4>
              <ul className="space-y-2 text-xs">
                <li><a href="#features" className="hover:text-[#0B3B60]">Features</a></li>
                <li><a href="#solutions" className="hover:text-[#0B3B60]">Industry Solutions</a></li>
                <li><a href="#architecture" className="hover:text-[#0B3B60]">System Architecture</a></li>
                <li><a href="#pricing" className="hover:text-[#0B3B60]">Pricing</a></li>
                <li><Link to="/dashboard" className="hover:text-[#0B3B60]">Customer Dashboard</Link></li>
              </ul>
            </div>

            <div>
              <h4 className="text-xs font-semibold text-[#0B3B60] uppercase tracking-wider mb-3">
                Contact
              </h4>
              <ul className="space-y-2 text-xs">
                <li className="flex items-center gap-2">
                  <Mail className="w-3.5 h-3.5 text-[#1A6B8E]" />
                  <span>hello@billguard.ai</span>
                </li>
                <li className="flex items-center gap-2">
                  <Phone className="w-3.5 h-3.5 text-[#1A6B8E]" />
                  <a href="tel:+918307738433" className="hover:text-[#0B3B60]">
                    +91 8307738433
                  </a>
                </li>
                <li className="flex items-center gap-2">
                  <Phone className="w-3.5 h-3.5 text-[#1A6B8E]" />
                  <span>+91 80 4123 8900</span>
                </li>
                <li className="flex items-center gap-2">
                  <MapPin className="w-3.5 h-3.5 text-[#1A6B8E]" />
                  <span>Purnia, Bihar</span>
                </li>
              </ul>
            </div>

            <div>
              <h4 className="text-xs font-semibold text-[#0B3B60] uppercase tracking-wider mb-3">
                Legal
              </h4>
              <ul className="space-y-2 text-xs">
                <li>
                  <button
                    type="button"
                    onClick={() => setLegalModal('privacy')}
                    className="hover:text-[#0B3B60]"
                  >
                    Privacy Policy
                  </button>
                </li>
                <li>
                  <button
                    type="button"
                    onClick={() => setLegalModal('terms')}
                    className="hover:text-[#0B3B60]"
                  >
                    Terms of Service
                  </button>
                </li>
              </ul>
            </div>
          </div>

          <div className="pt-6 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-500">
            <p>© 2026 BillGuard AI Technologies. All rights reserved.</p>
            <p>Frontend Demo Experience — Simulated Telemetry</p>
          </div>
        </div>
      </footer>

      {/* REQUEST DEMO MODAL */}
      <Modal
        open={demoModalOpen}
        onClose={() => setDemoModalOpen(false)}
        title="Book a BillGuard AI Demo"
        subtitle="See how AI cameras and dual POS analytics unify your operations."
      >
        {demoSubmitted ? (
          <div className="text-center py-4 space-y-4">
            <div className="w-12 h-12 rounded-full bg-emerald-50 text-[#2E8B57] flex items-center justify-center mx-auto">
              <CheckCircle2 className="w-6 h-6" />
            </div>
            <h4 className="text-lg font-semibold text-[#0B3B60]">Demo Request Logged (UI Preview)</h4>
            <p className="text-sm text-slate-600">
              Thanks, <span className="font-semibold">{demoForm.name || 'there'}</span>. In production, this submits to our FastAPI onboarding service. You can explore the interactive dashboard immediately below.
            </p>
            <div className="flex justify-center gap-3 pt-2">
              <button
                type="button"
                onClick={() => setDemoModalOpen(false)}
                className="px-4 py-2 rounded-lg border border-slate-200 text-sm font-medium text-slate-700"
              >
                Close
              </button>
              <Link
                to="/dashboard"
                className="px-4 py-2 rounded-lg bg-[#0B3B60] text-white text-sm font-medium"
              >
                Open Demo Dashboard
              </Link>
            </div>
          </div>
        ) : (
          <form onSubmit={handleDemoSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
              <input
                type="text"
                required
                placeholder="e.g. Aarav Mehta"
                value={demoForm.name}
                onChange={(e) => setDemoForm({ ...demoForm, name: e.target.value })}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 focus:border-[#0B3B60] outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Work Email</label>
              <input
                type="email"
                required
                placeholder="you@company.com"
                value={demoForm.email}
                onChange={(e) => setDemoForm({ ...demoForm, email: e.target.value })}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 focus:border-[#0B3B60] outline-none"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Industry</label>
                <select
                  value={demoForm.industry}
                  onChange={(e) => setDemoForm({ ...demoForm, industry: e.target.value })}
                  className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 bg-white outline-none"
                >
                  <option>Hotel</option>
                  <option>Restaurant</option>
                  <option>Shopping Mall</option>
                  <option>Hostel</option>
                  <option>Retail Store</option>
                  <option>Commercial Building</option>
                  <option>Bus / Transit Fleet</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Locations</label>
                <select
                  value={demoForm.locations}
                  onChange={(e) => setDemoForm({ ...demoForm, locations: e.target.value })}
                  className="w-full px-3 py-2 text-sm rounded-lg border border-slate-200 bg-white outline-none"
                >
                  <option>1–3 Locations</option>
                  <option>4–10 Locations</option>
                  <option>10+ Locations</option>
                </select>
              </div>
            </div>
            <button
              type="submit"
              className="w-full py-2.5 rounded-lg bg-[#0B3B60] hover:bg-[#082C48] text-white text-sm font-medium"
            >
              Request Guided Demo
            </button>
          </form>
        )}
      </Modal>

      {/* PRIVACY / TERMS MODAL */}
      <Modal
        open={legalModal !== null}
        onClose={() => setLegalModal(null)}
        title={legalModal === 'privacy' ? 'Privacy Policy (Preview)' : 'Terms of Service (Preview)'}
        subtitle="BillGuard AI Platform Governance"
      >
        {legalModal === 'privacy' ? (
          <div className="space-y-3 text-sm text-slate-600 leading-relaxed">
            <p>
              BillGuard AI processes anonymized entry/exit counts and aggregated occupancy metrics from connected IP cameras alongside POS transaction summaries.
            </p>
            <p>
              In this frontend demonstration environment, no external camera streams, personal video frames, or live payment credentials are collected or transmitted.
            </p>
          </div>
        ) : (
          <div className="space-y-3 text-sm text-slate-600 leading-relaxed">
            <p>
              This BillGuard AI web application demonstrates the SaaS user interface, analytics views, and device configuration workflows using realistic sample data.
            </p>
            <p>
              Production deployments require explicit camera RTSP authorization and POS API credentials managed within your FastAPI and PostgreSQL environment.
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
}
