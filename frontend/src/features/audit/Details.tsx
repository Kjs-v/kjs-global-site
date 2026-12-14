'use client';
// The Details cell of one log entry: 2 lines, and "Read more" when there is more than that.
import { useLayoutEffect, useRef, useState } from 'react';

type Item = { label: string; value: string };

export default function Details({ items }: { items: Item[] }) {
  const box = useRef<HTMLDListElement>(null);
  const [open, setOpen] = useState(false);
  const [long, setLong] = useState(false); // more than 2 lines: show the button

  useLayoutEffect(() => {
    const el = box.current;
    if (!el || open) return;
    // Runs once when watching starts, then on every size change (a narrower window wraps text onto more lines)
    const watch = new ResizeObserver(() => setLong(el.scrollHeight > el.clientHeight + 1));
    watch.observe(el);
    return () => watch.disconnect();
  }, [open]);

  if (items.length === 0) return <span className="text-portal-muted">—</span>;
  return (
    <div>
      <dl ref={box} className={`grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 ${open ? '' : 'max-h-[2.125rem] overflow-hidden'}`}>
        {items.map((d, i) => (
          <div key={i} className="contents">
            <dt className="text-portal-muted">{d.label}</dt>
            <dd className="min-w-0 break-words">{d.value}</dd>
          </div>
        ))}
      </dl>
      {(long || open) && (
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
          className="mt-1 font-semibold text-portal-gold-text hover:underline">
          {open ? 'Show less' : 'Read more'}
        </button>
      )}
    </div>
  );
}
