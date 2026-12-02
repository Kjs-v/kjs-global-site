// Floating click-to-chat button (bottom left, so it doesn't cover Koko on the right).
import { SITE } from '@/shared/lib/site';

/** The WhatsApp logo (also used in the "let's connect" popup) */
export function WhatsAppIcon({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2Zm5.3 14.1c-.2.6-1.3 1.2-1.8 1.2-.5.1-1 .2-3.3-.7-2.8-1.1-4.6-4-4.7-4.2-.1-.2-1.1-1.5-1.1-2.9 0-1.4.7-2 1-2.3.2-.3.5-.3.7-.3h.5c.2 0 .4 0 .6.5l.8 2c.1.2.1.4 0 .5l-.4.6-.3.4c-.1.1-.3.3-.1.6.2.3.7 1.2 1.6 1.9 1.1.9 2 1.2 2.3 1.4.3.1.5.1.6-.1l.9-1c.2-.3.4-.2.6-.1l1.9.9c.3.1.5.2.5.3.1.1.1.7-.1 1.3Z" />
    </svg>
  );
}

/** glowSeconds: a soft pulsing ring around the button (site_ui.ini glow); null = no ring */
export default function WhatsAppButton({ glowSeconds = null }: { glowSeconds?: number | null }) {
  return (
    <a
      href={`${SITE.whatsapp}?text=${encodeURIComponent('Hi KJS India, I have an enquiry.')}`}
      target="_blank"
      rel="noopener"
      aria-label="Chat with sales on WhatsApp"
      data-say="whatsapp"
      className={`fixed bottom-5 left-5 z-40 flex h-12 w-12 items-center justify-center rounded-full bg-[#25D366] text-white shadow-lg hover:scale-105 ${glowSeconds ? 'glow-ring' : ''}`}
      style={glowSeconds ? ({ '--glow-s': `${glowSeconds}s`, '--glow-color': 'rgba(37,211,102,0.7)' } as React.CSSProperties) : undefined}
    >
      <WhatsAppIcon />
    </a>
  );
}
