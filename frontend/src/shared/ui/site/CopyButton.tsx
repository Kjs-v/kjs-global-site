'use client';
// The new website look: "Copy address" / "Copy phone" / "Copy email": as words in features/contact/ContactBoxes (the
// contact page), as a symbol (`icon`) in the footer (shells/site/NewFooter). Copies `text` (shared/lib/copy.ts),
// then says "Copied" for as long as a short confirmation stays readable (briefMs; the public site has no
// confirm_seconds of its own, so briefMs's fallback applies). If the browser refuses, the text shows next to the
// button, selectable, and stays until the next click, so it can be copied by hand.
// icon: a small copy symbol instead of the words (the footer). It shows when the mouse is over its `group` parent or
// it has keyboard focus, and always on touch screens (no hover there); the label is its name for screen readers.
import { useEffect, useRef, useState } from 'react';
import { briefMs } from '@/shared/lib/brief';
import { copyText } from '@/shared/lib/copy';

type Props = { text: string; label: string; copiedLabel?: string; className?: string; icon?: boolean };

export default function CopyButton({ text, label, copiedLabel = 'Copied', className = '', icon = false }: Props) {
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

  if (icon) {
    return (
      <>
        <button
          type="button"
          onClick={onClick}
          aria-label={done === true ? copiedLabel : label}
          title={done === true ? copiedLabel : label}
          className={`inline-grid h-7 w-7 flex-none place-items-center rounded-md text-site-muted transition hover:bg-site-bg hover:text-site-rust focus-visible:opacity-100 group-hover:opacity-100 [@media(hover:none)]:opacity-100 ${done === null ? 'opacity-0' : 'opacity-100'} ${className}`}
        >
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            {done === true
              ? <path d="m5 12 5 5 9-10" />
              : <><rect x="9" y="9" width="12" height="12" rx="2" /><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1" /></>}
          </svg>
        </button>
        <span className="sr-only" aria-live="polite">{done === true ? copiedLabel : ''}</span>
        {done === false && <span className="basis-full select-all text-sm text-site-ink" aria-live="polite">{text}</span>}
      </>
    );
  }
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
