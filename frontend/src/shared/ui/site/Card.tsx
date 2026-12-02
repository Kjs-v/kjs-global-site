// The new website look: a rounded box with a thin border. `as="a"`-style links: wrap it in a Link instead.
import type { ReactNode } from 'react';

type Props = { children: ReactNode; className?: string; tone?: 'card' | 'cream'; hover?: boolean };

export default function Card({ children, className = '', tone = 'card', hover = false }: Props) {
  const bg = tone === 'cream' ? 'bg-site-cream' : 'bg-site-card';
  const lift = hover ? 'transition duration-300 hover:border-site-gold motion-safe:hover:-translate-y-1' : '';
  return <div className={`rounded-site border border-site-line ${bg} shadow-site ${lift} ${className}`}>{children}</div>;
}
