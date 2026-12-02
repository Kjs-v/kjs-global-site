// The new website look's footer (site_ui.ini new_look): address, phone and email, each with a copy button, and the
// quick links (Explore products, Private label, Partners, Contact, WhatsApp, Careers, LinkedIn). Partners and Contact are linked only
// here. LinkedIn shows only once SITE.linkedin has the company page's address.
import Image from 'next/image';
import Link from 'next/link';
import { SITE } from '@/shared/lib/site';
import { asset } from '@/shared/lib/assets';
import Container from '@/shared/ui/site/Container';
import CopyButton from '@/shared/ui/site/CopyButton';

type Props = { range: string; showPartners: boolean };

export default function NewFooter({ range, showPartners }: Props) {
  const links = [
    { href: '/products', label: 'Explore products' },
    { href: '/private-label', label: 'Private label' },
    ...(showPartners ? [{ href: '/partners', label: 'Partners' }] : []),
    { href: '/contact', label: 'Contact' },
  ];
  const box = 'rounded-site border border-site-line bg-site-card p-4';
  return (
    <footer className="mt-20 border-t border-site-line bg-site-cream text-site-ink">
      <Container className="grid gap-8 py-12 md:grid-cols-[1.2fr_2fr_1fr]">
        <div className="space-y-3">
          <Image src={asset('/images/kjs/logo/Kjs.png')} alt="KJS India" width={140} height={32} className="h-8 w-auto" />
          <p className="max-w-xs text-sm text-site-muted">Co-manufacturing and private label for {range}. Since {SITE.since}.</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className={`${box} sm:col-span-2`}>
            <p className="text-xs font-bold uppercase tracking-wide text-site-muted">Address</p>
            <p className="mt-1 text-sm">{SITE.address}</p>
            <div className="mt-2"><CopyButton text={SITE.address} label="Copy address" /></div>
          </div>
          <div className={box}>
            <p className="text-xs font-bold uppercase tracking-wide text-site-muted">Phone</p>
            <a href={`tel:${SITE.phone.replace(/\s/g, '')}`} className="mt-1 block text-sm font-semibold hover:text-site-rust">{SITE.phone}</a>
            <div className="mt-2"><CopyButton text={SITE.phone} label="Copy phone" /></div>
          </div>
          <div className={box}>
            <p className="text-xs font-bold uppercase tracking-wide text-site-muted">Email</p>
            <a href={`mailto:${SITE.email}`} className="mt-1 block break-all text-sm font-semibold hover:text-site-rust">{SITE.email}</a>
            <div className="mt-2"><CopyButton text={SITE.email} label="Copy email" /></div>
          </div>
        </div>
        <nav aria-label="Quick links" className="space-y-2 text-sm">
          <p className="text-xs font-bold uppercase tracking-wide text-site-muted">Quick links</p>
          {links.map((l) => <Link key={l.href} href={l.href} className="block hover:text-site-rust">{l.label}</Link>)}
          <a href={SITE.whatsapp} target="_blank" rel="noopener noreferrer" className="block hover:text-site-rust">WhatsApp</a>
          <a href={`mailto:${SITE.careers}`} className="block hover:text-site-rust">Careers</a>
          {SITE.linkedin && <a href={SITE.linkedin} target="_blank" rel="noopener noreferrer" className="block hover:text-site-rust">LinkedIn</a>}
        </nav>
      </Container>
      <div className="border-t border-site-line py-4 text-center text-xs text-site-muted">
        © {new Date().getFullYear()} KJS India Pvt. Ltd. All rights reserved.
      </div>
    </footer>
  );
}
