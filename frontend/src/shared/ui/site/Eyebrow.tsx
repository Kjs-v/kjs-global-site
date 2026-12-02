// The new website look: the small spaced-out label above a section title ("PRIVATE LABEL").
import type { ReactNode } from 'react';

export default function Eyebrow({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <p className={`text-sm font-extrabold uppercase tracking-[0.16em] text-site-muted ${className}`}>{children}</p>;
}
