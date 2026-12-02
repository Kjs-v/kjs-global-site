'use client';
// The new website look: the floating WhatsApp button (bottom left), shown once the visitor has scrolled
// site_ui.ini whatsapp_after_px (0 = always). Koko keeps its own button on the right (features/koko).
// The first paint already knows: with 0 it shows from the server; otherwise it appears on the first scroll check,
// which also runs at once on load (a page opened half-way down, or a back button, shows it straight away).
import { useEffect, useState } from 'react';
import WhatsAppButton from '@/features/contact/WhatsAppButton';
import { showWhatsApp } from './floating';

type Props = { whatsapp: boolean; afterPx: number; glowSeconds: number | null };

export default function FloatingButtons({ whatsapp, afterPx, glowSeconds }: Props) {
  const [shown, setShown] = useState(() => showWhatsApp(0, afterPx));
  useEffect(() => {
    if (!whatsapp) return;
    const check = () => setShown(showWhatsApp(window.scrollY, afterPx));
    check();
    window.addEventListener('scroll', check, { passive: true });
    return () => window.removeEventListener('scroll', check);
  }, [whatsapp, afterPx]);
  if (!whatsapp) return null;
  // hidden, not removed: no layout jump, and screen readers skip it until it shows
  return <div hidden={!shown}><WhatsAppButton glowSeconds={glowSeconds} /></div>;
}
