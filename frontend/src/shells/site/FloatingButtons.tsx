'use client';
// The new website look: the floating WhatsApp button (bottom left), shown once the visitor has scrolled
// site_ui.ini whatsapp_after_px (0 = always), or at once on a page too short to scroll that far. Koko keeps its own button on the right (features/koko).
// The first paint already knows: with 0 it shows from the server; otherwise it appears on the first scroll check,
// which also runs at once on load (a page opened half-way down, or a back button, shows it straight away).
// Once shown, it stays shown for the visit (the layout stays mounted between pages).
import { useEffect, useState } from 'react';
import WhatsAppButton from '@/features/contact/WhatsAppButton';
import { showWhatsApp } from './floating';

type Props = { whatsapp: boolean; afterPx: number; glowSeconds: number | null };

export default function FloatingButtons({ whatsapp, afterPx, glowSeconds }: Props) {
  const [shown, setShown] = useState(() => showWhatsApp(0, afterPx));
  useEffect(() => {
    if (!whatsapp) return;
    // How far the page can scroll changes when it grows (content loads) or the window is resized: checked each time
    const check = () => {
      // clientHeight: the visible height without a horizontal scrollbar (innerHeight counts it)
      const max = document.documentElement.scrollHeight - document.documentElement.clientHeight;
      // Once shown it stays (no blinking: a short loading screen shows it, the longer page must not hide it again)
      if (showWhatsApp(window.scrollY, afterPx, max)) setShown(true);
    };
    check();
    window.addEventListener('scroll', check, { passive: true });
    window.addEventListener('resize', check);
    // The whole page and the body (either can grow); an old browser without ResizeObserver keeps scroll / resize only
    const grows = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(check);
    grows?.observe(document.documentElement);
    grows?.observe(document.body);
    return () => {
      window.removeEventListener('scroll', check);
      window.removeEventListener('resize', check);
      grows?.disconnect();
    };
  }, [whatsapp, afterPx]);
  if (!whatsapp) return null;
  // hidden, not removed: no layout jump, and screen readers skip it until it shows
  return <div hidden={!shown}><WhatsAppButton glowSeconds={glowSeconds} /></div>;
}
