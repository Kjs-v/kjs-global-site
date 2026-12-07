// Contact: the office address, phone and email boxes of the contact page, each with a copy button. (The footer has its
// own four boxes, shells/site/NewFooter.)
import { SITE } from '@/shared/lib/site';
import CopyButton from '@/shared/ui/site/CopyButton';

const BOX = 'rounded-site border border-site-line bg-site-card p-4';
const LABEL = 'text-xs font-bold uppercase tracking-wide text-site-muted';

/** whatsapp: a WhatsApp link in the phone box */
export default function ContactBoxes({ whatsapp = false }: { whatsapp?: boolean }) {
  return (
    <div className="grid gap-3">
      <div className={BOX}>
        <p className={LABEL}>Office address</p>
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
