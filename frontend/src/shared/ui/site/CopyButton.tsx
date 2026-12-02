'use client';
// The new website look: "Copy address" / "Copy phone" in the contact footer. Copies `text`, then says "Copied" for a
// moment (as long as a short confirmation stays readable: briefMs). Where the browser blocks the clipboard (an old
// browser, a page not on https), it selects a hidden copy and asks the browser to copy that instead.
import { useEffect, useRef, useState } from 'react';
import { briefMs } from '@/shared/lib/brief';

type Props = { text: string; label: string; copiedLabel?: string; className?: string };

async function copy(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // blocked: try the old way below
  }
  try {
    const area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand('copy');
    area.remove();
    return ok;
  } catch {
    return false;
  }
}

export default function CopyButton({ text, label, copiedLabel = 'Copied', className = '' }: Props) {
  const [done, setDone] = useState<null | boolean>(null); // null = not clicked yet; false = the browser refused
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  const onClick = async () => {
    const ok = await copy(text);
    setDone(ok);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setDone(null), briefMs(copiedLabel, 2));
  };

  return (
    <button
      type="button"
      onClick={onClick}
      className={`min-h-9 rounded-lg border border-site-line bg-site-card px-3 text-[13px] font-bold text-site-rust ${className}`}
    >
      <span aria-live="polite">{done === true ? copiedLabel : done === false ? text : label}</span>
    </button>
  );
}
