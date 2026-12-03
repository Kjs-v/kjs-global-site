// Contact: the address, phone and email boxes of the new website look, each with a copy button (the new footer and
// the contact page). `wide`: the address box spans both columns (the footer); the contact page stacks them.
import { SITE } from '@/shared/lib/site';
import CopyButton from '@/shared/ui/site/CopyButton';

const BOX = 'rounded-site border border-site-line bg-site-card p-4';
const LABEL = 'text-xs font-bold uppercase tracking-wide text-site-muted';

/** wide: the address spans both columns (the footer). whatsapp: a WhatsApp link in the phone box (the contact page;
 *  the footer has its own WhatsApp quick link). */
export default function ContactBoxes({ wide = true, whatsapp = false }: { wide?: boolean; whatsapp?: boolean }) {
  return (
    <div className={`grid gap-3 ${wide ? 'sm:grid-cols-2' : ''}`}>
      <div className={`${BOX} ${wide ? 'sm:col-span-2' : ''}`}>
        <p className={LABEL}>Address</p>
        <p className="mt-1 text-sm">{SITE.address}</p>
        <div className="mt-2"><CopyButton text={SITE.address} label="Copy address" /></div>
      </div>
      <div className={BOX}>
        <p className={LABEL}>{whatsapp ? 'Phone / WhatsApp' : 'Phone'}</p>
        <a href={`tel:${SITE.phone.replace(/\s/g, '')}`} className="mt-1 block text-sm font-semibold hover:text-site-rust">{SITE.phone}</a>
        {whatsapp && <a href={SITE.whatsapp} target="_blank" rel="noopener noreferrer" className="mt-1 inline-block text-sm text-site-rust underline">Chat on WhatsApp</a>}
        <div className="mt-2"><CopyButton text={SITE.phone} label="Copy phone" /></div>
      </div>
      <div className={BOX}>
        <p className={LABEL}>Email</p>
        <a href={`mailto:${SITE.email}`} className="mt-1 block break-all text-sm font-semibold hover:text-site-rust">{SITE.email}</a>
        <div className="mt-2"><CopyButton text={SITE.email} label="Copy email" /></div>
      </div>
    </div>
  );
}
