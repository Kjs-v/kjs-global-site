// "Need help now? Call …, WhatsApp us or email …": the one line every error page and the 404 end with (CR4), so a buyer
// who hits a wrong page can still reach sales. One copy, used by ErrorPanel and the website's 404.
import { SITE } from '@/shared/lib/site';

export default function HelpLine({ className = '', linkClass = 'font-semibold underline' }: { className?: string; linkClass?: string }) {
  return (
    <p className={className}>
      Need help now? Call{' '}
      <a href={`tel:${SITE.phone.replace(/\s/g, '')}`} className={linkClass}>{SITE.phone}</a>
      , <a href={SITE.whatsapp} target="_blank" rel="noopener noreferrer" className={linkClass}>WhatsApp us</a>
      {' '}or email <a href={`mailto:${SITE.email}`} className={linkClass}>{SITE.email}</a>.
    </p>
  );
}
