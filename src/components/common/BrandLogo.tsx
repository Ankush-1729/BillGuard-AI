interface BrandLogoProps {
  variant?: 'dark' | 'light';
  size?: 'sm' | 'md' | 'lg';
  showTagline?: boolean;
  mode?: 'inline' | 'full';
}

export function BrandLogo({
  variant = 'light',
  size = 'md',
  showTagline = false,
  mode = 'inline',
}: BrandLogoProps) {
  if (mode === 'full') {
    const heightClass = size === 'sm' ? 'h-16' : size === 'lg' ? 'h-28' : 'h-20';
    return (
      <div
        className={`inline-flex items-center justify-center select-none ${
          variant === 'dark' ? 'bg-white rounded-xl px-4 py-3' : ''
        }`}
      >
        <img
          src="/billguard-logo.png"
          alt="BillGuard AI — Visitor Intelligence & Security"
          className={`${heightClass} w-auto object-contain`}
        />
      </div>
    );
  }

  const iconDim = size === 'sm' ? 'h-8 w-8' : size === 'lg' ? 'h-11 w-11' : 'h-9 w-9';
  const titleClass =
    size === 'sm'
      ? 'text-[15px] font-bold tracking-tight'
      : size === 'lg'
      ? 'text-xl font-bold tracking-tight'
      : 'text-[17px] font-bold tracking-tight';

  const textColor = variant === 'dark' ? 'text-white' : 'text-[#0B3B60]';
  const accentColor = variant === 'dark' ? 'text-emerald-300' : 'text-[#1A6B8E]';
  const subColor = variant === 'dark' ? 'text-slate-300' : 'text-slate-500';

  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <div
        className={`${iconDim} rounded-lg flex items-center justify-center shrink-0 ${
          variant === 'dark' ? 'bg-white/95 p-0.5' : ''
        }`}
      >
        <img
          src="/billguard-emblem.png"
          alt="BillGuard AI Shield Emblem"
          className="w-full h-full object-contain"
        />
      </div>
      <div className="leading-none">
        <div className={`${titleClass} ${textColor}`}>
          BillGuard <span className={accentColor}>AI</span>
        </div>
        {showTagline && (
          <p className={`text-[10px] mt-0.5 font-semibold tracking-wide uppercase ${subColor}`}>
            Visitor Intelligence &amp; Security
          </p>
        )}
      </div>
    </div>
  );
}
