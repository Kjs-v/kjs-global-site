// Packs: the big pack drawings of "Choose your pack" and the minimum order picture (the catalogue design, 7 Dec 2026):
// stick pack, sachet, glass jar, PET jar, tin, pouch, and a shipping container. Drawn in SVG (no image files).
// A bag or box (no drawing in the design) uses the small line icon, larger. `id` keeps two tins' gradients apart.
import { useId } from 'react';
import PackIconSvg from './PackIcons';
import type { PackArt as Art } from './packs';

const ART: Record<Exclude<Art, 'bag' | 'box'> | 'cont', { viewBox: string; body: (id: string) => React.ReactNode }> = {
  stick: { viewBox: '0 0 60 80', body: (id: string) => <><rect x="22" y="3" width="16" height="74" rx="1.500" fill="#f4f6f9" stroke="#8593a8" strokeWidth="1"/><path d="M22 6h16M22 8h16" stroke="#b3bfce" strokeWidth=".8"/><path d="M22 72h16M22 74h16" stroke="#b3bfce" strokeWidth=".8"/><rect x="22.5" y="14" width="15" height="52" fill="#6b3f22"/><rect x="22.5" y="16" width="15" height="1.5" fill="#f4b952"/><rect x="22.5" y="62.5" width="15" height="1.5" fill="#f4b952"/><circle cx="30" cy="40" r="3" fill="#f7efe0"/></> },
  sachet: { viewBox: '0 0 60 80', body: (id: string) => <><rect x="10" y="10" width="40" height="60" rx="2" fill="#f4f6f9" stroke="#8593a8" strokeWidth="1"/><path d="M10 13h40M10 15h40" stroke="#b3bfce" strokeWidth=".8"/><path d="M10 65h40M10 67h40" stroke="#b3bfce" strokeWidth=".8"/><rect x="10.5" y="21" width="39" height="38" fill="#6b3f22"/><rect x="10.5" y="23" width="39" height="1.5" fill="#f4b952"/><rect x="10.5" y="55.5" width="39" height="1.5" fill="#f4b952"/><circle cx="30" cy="40" r="7.6" fill="#f7efe0"/></> },
  jar: { viewBox: '0 0 60 80', body: (id: string) => <><rect x="17" y="5" width="26" height="12" rx="2" fill="#16213a"/><path d="M19 17h22v3c7 2 10 6 10 12v36c0 4-3 7-7 7H16c-4 0-7-3-7-7V32c0-6 3-10 10-12z" fill="#e8eff6" stroke="#8593a8" strokeWidth="1"/><path d="M11.500 35h37v32c0 3-2 5-5 5h-27c-3 0-5-2-5-5z" fill="#4a2a17"/><rect x="9.500" y="40" width="41" height="24" fill="#f7efe0"/><rect x="9.500" y="42" width="41" height="1.500" fill="#b9860f"/><circle cx="30" cy="52" r="5" fill="#6b3f22"/><path d="M15 25v46" stroke="#fff" strokeWidth="2" strokeOpacity=".55" strokeLinecap="round"/></> },
  pet: { viewBox: '0 0 60 80', body: (id: string) => <><rect x="11" y="4" width="38" height="13" rx="2.500" fill="#b9860f"/><path d="M15 6v9M20 6v9M25 6v9M30 6v9M35 6v9M40 6v9M45 6v9" stroke="#fff" strokeOpacity=".4"/><rect x="9" y="18" width="42" height="58" rx="5" fill="#f4f6f9" stroke="#8593a8" strokeWidth="1"/><rect x="9.500" y="23" width="41" height="6" fill="#4a2a17"/><rect x="9.5" y="31" width="41" height="36" fill="#6b3f22"/><rect x="9.5" y="33" width="41" height="1.5" fill="#f4b952"/><rect x="9.5" y="63.5" width="41" height="1.5" fill="#f4b952"/><circle cx="30" cy="49" r="7.2" fill="#f7efe0"/></> },
  tin: { viewBox: '0 0 60 80', body: (id: string) => <><path d="M4 25v38c0 5.500 11.600 10 26 10s26-4.500 26-10V25z" fill={`url(#${id}-tinb)`}/><circle cx="30" cy="51" r="14.500" fill="#33130f"/><path d="M22 54.500h16c0 6-1.500 11-3 14.500H25c-1.500-3.500-3-8.500-3-14.500z" fill="#f4b952"/><path d="M38 57c5-1 5.500 6.500-1.500 7" fill="none" stroke="#f4b952" strokeWidth="2"/><ellipse cx="30" cy="54.500" rx="8" ry="2.400" fill="#f7efe0"/><ellipse cx="30" cy="54.700" rx="6.400" ry="1.600" fill="#4a2a17"/><g fill="#8a5230" stroke="#33130f" strokeWidth=".6"><ellipse cx="26.500" cy="45" rx="2.700" ry="4.200" transform="rotate(-24 26.500 45)"/><ellipse cx="33.500" cy="45" rx="2.700" ry="4.200" transform="rotate(24 33.500 45)"/></g><path d="M4 63c0 5.500 11.600 10 26 10s26-4.500 26-10" fill="none" stroke={`url(#${id}-tinm)`} strokeWidth="3.200"/><ellipse cx="30" cy="24" rx="27" ry="9" fill={`url(#${id}-tinm)`} stroke="#8d7434" strokeWidth=".8"/><ellipse cx="30" cy="23.400" rx="24.500" ry="7.400" fill="#a88f4c"/><ellipse cx="30" cy="22" rx="21.500" ry="6.600" fill={`url(#${id}-tinm)`} stroke="#8d7434" strokeWidth=".7"/><ellipse cx="30" cy="22.300" rx="18" ry="4.900" fill="#d8c68c" stroke="#a88f4c" strokeWidth=".7"/><path d="M9 36v26" stroke="#fff" strokeOpacity=".3" strokeWidth="2" strokeLinecap="round"/></> },
  pouch: { viewBox: '0 0 60 80', body: (id: string) => <><path d="M11 5h38l3 64c0 4-9 7-22 7S8 73 8 69z" fill="#f4f6f9" stroke="#8593a8" strokeWidth="1"/><path d="M11 7h38M11 9h38" stroke="#b3bfce" strokeWidth=".8"/><path d="M10.500 17h39" stroke="#8593a8" strokeDasharray="2 1.500"/><path d="M10 24h40l1.600 36H8.400z" fill="#6b3f22"/><path d="M9.900 26.500h40.200M8.600 57.500h42.800" stroke="#f4b952" strokeWidth="1.500"/><circle cx="30" cy="42" r="8" fill="#f7efe0"/></> },
  cont: { viewBox: '0 0 200 128', body: (id: string) => <><path d="M14 96 64 117 192 88 140 72z" fill="#000" fillOpacity=".16"/><path d="M14 38 140 16l50 14L64 52z" fill="#4b86b8" stroke="#173a5a" strokeLinejoin="round"/><path d="M14 38 64 52v60L14 92z" fill="#1f4e79" stroke="#173a5a" strokeLinejoin="round"/><path d="m64 52 126-22v54L64 112z" fill="#2f6ea3" stroke="#173a5a" strokeLinejoin="round"/><path d="M70.3 53.9V107.6M76.6 52.8V106.2M82.9 51.7V104.8M89.2 50.6V103.4M95.5 49.5V102.0M101.8 48.4V100.6M108.1 47.3V99.2M114.4 46.2V97.8M120.7 45.1V96.4M127.0 44.0V95.0M133.3 42.9V93.6M139.6 41.8V92.2M145.9 40.7V90.8M152.2 39.6V89.4M158.5 38.5V88.0M164.8 37.4V86.6M171.1 36.3V85.2M177.4 35.2V83.8M183.7 34.1V82.4" stroke="#235a88" strokeWidth="2"/><path d="m64 54 126-22M64 110l126-28" stroke="#f4b952" strokeWidth="2.4"/><path d="M39 45v57" stroke="#173a5a" strokeWidth="1.6"/><path d="M23 42v52M32 44.500v53M46 48.500v54.500M56 51.500v55" stroke="#c9d6e2" strokeWidth="1.5"/><path d="m29 72 6 2M43 76l6 2" stroke="#f4b952" strokeWidth="2.6" strokeLinecap="round"/><text transform="matrix(1 -.19 0 1 80 88)" fontFamily="Plus Jakarta Sans,Arial,sans-serif" fontWeight="800" fontSize="17" letterSpacing="1" fill="#fff">KJS INDIA</text></> },
};

/** The tin's two gradients (body and gold rims); the other drawings use flat colours. */
function TinDefs({ id }: { id: string }) {
  return (
    <defs>
      <linearGradient id={`${id}-tinb`} x1="0" x2="1"><stop offset="0" stopColor="#4a1510" /><stop offset=".3" stopColor="#a32a1e" /><stop offset=".7" stopColor="#a32a1e" /><stop offset="1" stopColor="#5c1812" /></linearGradient>
      <linearGradient id={`${id}-tinm`} x1="0" x2="1"><stop offset="0" stopColor="#a88f4c" /><stop offset=".25" stopColor="#f6ebc2" /><stop offset=".6" stopColor="#cdb774" /><stop offset="1" stopColor="#a88f4c" /></linearGradient>
    </defs>
  );
}

/** A pack drawing (or the container: art="cont"). Decoration only: the words next to it say what it is. */
export default function PackArtSvg({ art, className = 'h-[120px] w-[90px]' }: { art: Art | 'cont'; className?: string }) {
  const id = useId().replace(/:/g, '');
  if (art === 'bag' || art === 'box') return <span className={`grid place-items-center text-site-navy ${className}`}><PackIconSvg icon={art} size={72} /></span>;
  const a = ART[art];
  return (
    <svg viewBox={a.viewBox} className={className} aria-hidden="true" focusable="false">
      {art === 'tin' && <TinDefs id={id} />}
      {a.body(id)}
    </svg>
  );
}
