// The website's footer (the new look, D4): address, phone and email, each with a copy button, and the
// quick links (Explore products, Private label, Partners, Contact, WhatsApp, Careers, LinkedIn). Partners and Contact are linked only
// here. LinkedIn: SITE.linkedin (decision 19; empty would hide the link).
import Image from 'next/image';
import Link from 'next/link';
import { SITE } from '@/shared/lib/site';
import { asset } from '@/shared/lib/assets';
import Container from '@/shared/ui/site/Container';
import { ContactBoxes } from '@/features/contact';

type Props = { range: string; showPartners: boolean };

export default function NewFooter({ range, showPartners }: Props) {
  const links = [
    { href: '/products', label: 'Explore products' },
    { href: '/private-label', label: 'Private label' },
    ...(showPartners ? [{ href: '/partners', label: 'Partners' }] : []),
    { href: '/contact', label: 'Contact' },
  ];
  return (
    <footer className="mt-20 border-t border-site-line bg-site-cream text-site-ink">
      <Container className="grid gap-8 py-12 md:grid-cols-[1.2fr_2fr_1fr]">
        <div className="space-y-3">
          {/* dark letters on the light theme, white letters on the dark one (as in the header); both load at once
              (a hidden lazy image isn't fetched, so it would pop in late after switching theme) */}
          <Image src={asset('/images/kjs/logo/Kjs-dark.png')} alt="KJS India" width={140} height={36} loading="eager" className="h-8 w-auto dark:hidden" />
          <Image src={asset('/images/kjs/logo/Kjs.png')} alt="KJS India" width={140} height={36} loading="eager" className="hidden h-8 w-auto dark:block" />
          <p className="max-w-xs text-sm text-site-muted">Co-manufacturing and private label for {range}. Since {SITE.since}.</p>
        </div>
        <ContactBoxes />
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
