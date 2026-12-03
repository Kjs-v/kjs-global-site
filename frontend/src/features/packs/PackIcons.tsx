// Packs: one small line drawing per pack kind (SVG, no image files). An unknown kind gets the plain box (packs.ts).
import type { PackIcon } from './packs';

const PATHS: Record<PackIcon, React.ReactNode> = {
  stick: <><rect x="10" y="3" width="4" height="18" rx="1" /><path d="M10 6h4M10 18h4" /></>,
  sachet: <><rect x="5" y="5" width="14" height="14" rx="1" /><path d="M5 8h14M5 16h14" /></>,
  jar: <><rect x="7" y="3" width="10" height="3" rx="1" /><path d="M6 8a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2z" /></>,
  pouch: <path d="M7 3h10l-1 3 2 13a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L8 6z" />,
  tin: <><ellipse cx="12" cy="5" rx="6" ry="2" /><path d="M6 5v14c0 1.1 2.7 2 6 2s6-.9 6-2V5" /></>,
  bag: <path d="M6 7h12l1 14H5zM9 7V5a3 3 0 0 1 6 0v2" />,
  box: <><path d="M3 7l9-4 9 4-9 4z" /><path d="M3 7v10l9 4 9-4V7M12 11v10" /></>,
};

export default function PackIconSvg({ icon, size = 28 }: { icon: PackIcon; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" aria-hidden="true">
      {PATHS[icon] ?? PATHS.box}
    </svg>
  );
}
