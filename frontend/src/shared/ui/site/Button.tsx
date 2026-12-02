// The new website look: a pill-shaped button or link. `href` makes it a link (our own pages through next/link,
// outside addresses open in a new tab); without `href` it is a <button>.
import Link from 'next/link';
import type { ReactNode } from 'react';

type Common = { children: ReactNode; tone?: 'accent' | 'navy' | 'ghost'; size?: 'md' | 'lg'; className?: string };
type AsLink = Common & { href: string; onClick?: never; type?: never; disabled?: never };
type AsButton = Common & { href?: undefined; onClick?: () => void; type?: 'button' | 'submit'; disabled?: boolean };

const TONE = {
  accent: 'bg-site-accent text-site-on-accent hover:shadow-[0_0_26px_rgb(var(--site-accent)/0.45)]',
  navy: 'bg-site-navy text-site-bg hover:opacity-90',
  ghost: 'border border-site-line bg-site-card text-site-navy hover:border-site-gold',
};
const SIZE = { md: 'min-h-11 px-5 text-[15px]', lg: 'min-h-[52px] px-7 text-base' };

export const buttonClass = (tone: Common['tone'] = 'accent', size: Common['size'] = 'md', extra = '') =>
  `inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-full font-bold no-underline transition ${TONE[tone]} ${SIZE[size]} disabled:opacity-50 ${extra}`;

export default function Button(props: AsLink | AsButton) {
  const cls = buttonClass(props.tone, props.size, props.className);
  if (props.href !== undefined) {
    const outside = /^(https?:)?\/\//.test(props.href);
    return outside
      ? <a href={props.href} className={cls} target="_blank" rel="noopener noreferrer">{props.children}</a>
      : <Link href={props.href} className={cls}>{props.children}</Link>;
  }
  return (
    <button type={props.type ?? 'button'} onClick={props.onClick} disabled={props.disabled} className={cls}>
      {props.children}
    </button>
  );
}
