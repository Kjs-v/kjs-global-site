// Koko's face on the "Ask Koko" button (the catalogue design, 7 Dec 2026): a small robot on a gold circle. Its eyes
// blink (globals.css .koko-eye; still with "reduce motion"). Decoration only: the button's words say what it is.
export default function KokoBot({ className = 'h-[50px] w-[50px]' }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={`flex-none ${className}`} aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="koko-head" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ffffff" /><stop offset="1" stopColor="#c9d3e3" /></linearGradient>
        <linearGradient id="koko-gold" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#f7d778" /><stop offset="1" stopColor="#b9860f" /></linearGradient>
        <linearGradient id="koko-visor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#1c2a47" /><stop offset="1" stopColor="#080e1a" /></linearGradient>
      </defs>
      <circle cx="32" cy="32" r="32" fill="url(#koko-gold)" />
      <path d="M14 64c1-11 8.5-16 18-16s17 5 18 16z" fill="url(#koko-head)" />
      <circle cx="32" cy="55" r="3" fill="#25d3a6" />
      <path d="M32 8v7" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" />
      <circle cx="32" cy="7.5" r="3.2" fill="#25d3a6" />
      <rect x="8.5" y="25" width="7" height="13" rx="3.5" fill="#101a2e" />
      <rect x="48.5" y="25" width="7" height="13" rx="3.5" fill="#101a2e" />
      <rect x="12.5" y="14" width="39" height="33" rx="14" fill="url(#koko-head)" />
      <rect x="17" y="20" width="30" height="21" rx="10" fill="url(#koko-visor)" />
      <path d="M21 24c3-2.5 8-3 12-3" fill="none" stroke="#ffffff55" strokeWidth="1.8" strokeLinecap="round" />
      <ellipse className="koko-eye" cx="25.5" cy="29.5" rx="3" ry="3.8" fill="#4fe3ff" />
      <ellipse className="koko-eye" cx="38.5" cy="29.5" rx="3" ry="3.8" fill="#4fe3ff" />
      <path d="M27.5 35.5c2.6 2.4 6.4 2.4 9 0" fill="none" stroke="#4fe3ff" strokeWidth="2" strokeLinecap="round" />
      <path d="M52 38c0 6-5 8.5-11 8.5" fill="none" stroke="#101a2e" strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="40" cy="46.5" r="2.3" fill="#101a2e" />
    </svg>
  );
}
