// The website's footer (the catalogue design, 7 Dec 2026, made more compact): "Contact & location", a "Chat with sales"
// button (WhatsApp), four boxes (office address, phone, email, quick links) over the factory photo, and the © line.
// Address, phone and email copy with a small symbol that shows on hover (always on touch screens). Partners and
// Contact are linked only here. LinkedIn: SITE.linkedin (decision 19; empty would hide the link).
import Image from 'next/image';
import Link from 'next/link';
import { SITE } from '@/shared/lib/site';
import { asset } from '@/shared/lib/assets';
import { buttonClass } from '@/shared/ui/site/Button';
import Container from '@/shared/ui/site/Container';
import CopyButton from '@/shared/ui/site/CopyButton';

const BOX = 'min-w-0 rounded-xl border border-site-line bg-site-card/85 p-4 text-[15px] text-site-ink';
const TITLE = 'mb-1.5 text-base font-extrabold tracking-tight text-site-navy';
const VALUE = 'font-bold text-blue-900 [overflow-wrap:anywhere] hover:underline dark:text-site-rust';
// A value with its copy symbol: the symbol shows while the mouse is anywhere on this line. It wraps, so when the
// browser refuses to copy, the text CopyButton shows for copying by hand gets its own line below (basis-full)
const ROW = 'group flex flex-wrap items-start gap-1';
// The address takes the room left next to the symbol (flex-1 from 0), so its long text never pushes the symbol to
// the next line (phone and email are short: they keep their own width, the symbol right after them)
const GROW = 'min-w-0 flex-1';

export default function NewFooter({ showPartners }: { showPartners: boolean }) {
  const links = [
    { href: '/products', label: 'Product catalogue' },
    { href: '/private-label', label: 'Private label' },
    ...(showPartners ? [{ href: '/partners', label: 'Partners' }] : []),
    { href: '/contact', label: 'Contact' },
  ];
  return (
    <footer className="relative isolate mt-12 overflow-hidden pt-9">
      {/* The factory photo, washed out by site-footer-scrim (tokens.css) so the boxes stay readable, light and dark */}
      <Image src={asset('/images/kjs/bg/kjs-factory.jpg')} alt="" fill sizes="100vw" className="-z-20 object-cover object-[center_55%]" />
      <div className="site-footer-scrim absolute inset-0 -z-10" aria-hidden="true" />
      <Container>
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-xs font-extrabold uppercase tracking-[0.16em] text-site-rust">Contact &amp; location</p>
            <h2 className="mt-1 text-[clamp(24px,2.4vw,34px)] font-extrabold leading-tight text-site-navy">Get in touch with KJS India</h2>
          </div>
          <a href={SITE.whatsapp} target="_blank" rel="noopener noreferrer" className={buttonClass('navy', 'md', 'dark:bg-site-accent dark:text-site-on-accent')}>
            Chat with sales <span aria-hidden="true">↗</span>
          </a>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className={BOX}>
            <h3 className={TITLE}>Office address</h3>
            <div className={ROW}>
              <p className={`${GROW} leading-snug`}>{SITE.address}</p>
              <CopyButton icon text={SITE.address} label="Copy address" />
            </div>
          </div>
          <div className={BOX}>
            <h3 className={TITLE}>Phone</h3>
            <p className="leading-snug">Sales team</p>
            <div className={ROW}>
              <a href={`tel:${SITE.phone.replace(/\s/g, '')}`} className={`${VALUE} min-w-0`}>{SITE.phone}</a>
              <CopyButton icon text={SITE.phone} label="Copy phone" />
            </div>
          </div>
          <div className={BOX}>
            <h3 className={TITLE}>Email</h3>
            <p className="leading-snug">General enquiries</p>
            <div className={ROW}>
              <a href={`mailto:${SITE.email}`} className={`${VALUE} min-w-0`}>{SITE.email}</a>
              <CopyButton icon text={SITE.email} label="Copy email" />
            </div>
          </div>
          <nav aria-label="Quick links" className={BOX}>
            <h3 className={TITLE}>Quick links</h3>
            <div className="grid grid-cols-2 gap-x-3 gap-y-1">
              {links.map((l) => <Link key={l.href} href={l.href} className={VALUE}>{l.label}</Link>)}
              {SITE.linkedin && <a href={SITE.linkedin} target="_blank" rel="noopener noreferrer" className={VALUE}>LinkedIn</a>}
            </div>
          </nav>
        </div>
        {/* pb-20: room for the floating WhatsApp and Ask Koko buttons, so they never cover the © line */}
        <p className="mt-5 border-t border-site-line/70 pb-20 pt-3 text-center text-sm text-site-muted">
          © {new Date().getFullYear()} KJS India Pvt. Ltd. All rights reserved.
        </p>
      </Container>
    </footer>
  );
}
