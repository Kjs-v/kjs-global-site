'use client';
// The new website look: "Copy address" / "Copy phone" / "Copy email" in features/contact/ContactBoxes (the new footer
// and the contact page). Copies `text` (shared/lib/copy.ts),
// then says "Copied" for as long as a short confirmation stays readable (briefMs; the public site has no
// confirm_seconds of its own, so briefMs's fallback applies). If the browser refuses, the text shows next to the
// button, selectable, and stays until the next click, so it can be copied by hand.
import { useEffect, useRef, useState } from 'react';
import { briefMs } from '@/shared/lib/brief';
import { copyText } from '@/shared/lib/copy';

type Props = { text: string; label: string; copiedLabel?: string; className?: string };

export default function CopyButton({ text, label, copiedLabel = 'Copied', className = '' }: Props) {
  const [done, setDone] = useState<null | boolean>(null); // null = not clicked yet; false = the browser refused
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mounted = useRef(true);
  const latest = useRef(0); // a double click: only the latest click's result is shown
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (timer.current) clearTimeout(timer.current);
    };
  }, []);

  const onClick = async () => {
    const mine = ++latest.current;
    const ok = await copyText(text);
    if (!mounted.current || mine !== latest.current) return; // left the page, or a newer click is in charge
    setDone(ok);
    if (timer.current) clearTimeout(timer.current);
    if (ok) timer.current = setTimeout(() => setDone(null), briefMs(copiedLabel));
  };

  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <button
        type="button"
        onClick={onClick}
        className={`min-h-9 rounded-lg border border-site-line bg-site-card px-3 text-[13px] font-bold text-site-rust ${className}`}
      >
        <span aria-live="polite">{done === true ? copiedLabel : label}</span>
      </button>
      {done === false && <span className="select-all text-sm text-site-ink" aria-live="polite">{text}</span>}
    </span>
  );
}
