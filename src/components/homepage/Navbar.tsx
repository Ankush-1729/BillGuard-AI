import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Menu, X, ArrowRight } from 'lucide-react';
import { BrandLogo } from '../common/BrandLogo';

const NAV_LINKS = [
  { label: 'Home', href: '#home' },
  { label: 'Features', href: '#features' },
  { label: 'Solutions', href: '#solutions' },
  { label: 'Architecture', href: '#architecture' },
  { label: 'Pricing', href: '#pricing' },
  { label: 'About', href: '#about' },
];

export function Navbar({ onBookDemo }: { onBookDemo: () => void }) {
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  return (
    <header
      className={`sticky top-0 z-40 transition-all duration-150 bg-white/95 backdrop-blur-md border-b ${
        scrolled ? 'border-slate-200 shadow-[0_1px_3px_rgba(11,59,96,0.06)]' : 'border-slate-200/70'
      }`}
    >
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex h-16 items-center justify-between gap-4">
          <a href="#home" className="focus:outline-none">
            <BrandLogo variant="light" size="md" showTagline />
          </a>

          <nav className="hidden lg:flex items-center gap-6" aria-label="Primary navigation">
            {NAV_LINKS.map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="text-sm font-medium text-slate-600 hover:text-[#0B3B60] transition-colors"
              >
                {item.label}
              </a>
            ))}
          </nav>

          <div className="hidden md:flex items-center gap-2.5">
            <Link
              to="/login"
              className="px-3.5 py-2 text-sm font-medium text-slate-700 hover:text-[#0B3B60] rounded-lg hover:bg-slate-100 transition-colors"
            >
              Login
            </Link>
            <Link
              to="/get-started"
              className="inline-flex items-center gap-1.5 px-4 py-2 text-sm font-medium text-white bg-[#0B3B60] hover:bg-[#082C48] rounded-lg transition-colors"
            >
              <span>Get Started</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          <button
            type="button"
            onClick={() => setMobileOpen((o) => !o)}
            className="lg:hidden p-2 rounded-lg text-slate-600 hover:text-[#0B3B60] hover:bg-slate-100"
            aria-label="Toggle mobile menu"
          >
            {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>

        {mobileOpen && (
          <div className="lg:hidden pb-4 pt-2 border-t border-slate-200 space-y-1">
            {NAV_LINKS.map((item) => (
              <a
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className="block px-3 py-2 rounded-lg text-sm font-medium text-slate-700 hover:bg-slate-100"
              >
                {item.label}
              </a>
            ))}
            <div className="pt-2 flex flex-col gap-2">
              <Link
                to="/login"
                onClick={() => setMobileOpen(false)}
                className="w-full text-center px-4 py-2 text-sm font-medium text-[#0B3B60] border border-slate-300 rounded-lg hover:bg-slate-50"
              >
                Login
              </Link>
              <Link
                to="/get-started"
                onClick={() => setMobileOpen(false)}
                className="w-full text-center px-4 py-2 text-sm font-medium text-white bg-[#0B3B60] rounded-lg"
              >
                Get Started
              </Link>
              <button
                type="button"
                onClick={() => {
                  setMobileOpen(false);
                  onBookDemo();
                }}
                className="w-full text-center px-4 py-2 text-sm font-medium text-[#1A6B8E] hover:underline"
              >
                Book a Demo
              </button>
            </div>
          </div>
        )}
      </div>
    </header>
  );
}
