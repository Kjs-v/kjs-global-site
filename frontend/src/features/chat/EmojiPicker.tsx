'use client';
// The emoji picker: groups as tabs, then a grid. Used by the message box (adds the emoji to the text) and by
// reactions ("more" in the quick picker). Escape or a click outside closes it.
import { useEffect, useRef, useState } from 'react';
import { EMOJI_GROUPS } from './emoji';

export default function EmojiPicker({ onPick, onClose, className = '' }: {
  onPick: (emoji: string) => void; onClose: () => void; className?: string;
}) {
  const [group, setGroup] = useState(EMOJI_GROUPS[0].key);
  const box = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; });

  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && close.current();
    const outside = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) close.current(); };
    window.addEventListener('keydown', esc);
    document.addEventListener('mousedown', outside);
    return () => { window.removeEventListener('keydown', esc); document.removeEventListener('mousedown', outside); };
  }, []);

  const shown = EMOJI_GROUPS.find((g) => g.key === group) ?? EMOJI_GROUPS[0];
  return (
    <div ref={box} role="dialog" aria-label="Pick an emoji" className={`z-20 w-72 rounded-xl border bg-white shadow-lg ${className}`}>
      <div role="tablist" aria-label="Emoji groups" className="flex border-b px-1">
        {EMOJI_GROUPS.map((g) => (
          <button key={g.key} type="button" role="tab" aria-selected={g.key === group} title={g.label} onClick={() => setGroup(g.key)}
            className={`flex-1 py-1.5 text-lg ${g.key === group ? 'border-b-2 border-amber-500' : 'opacity-60 hover:opacity-100'}`}>
            {g.icon}
          </button>
        ))}
      </div>
      <p className="px-2 pt-1.5 text-[11px] font-semibold text-slate-400">{shown.label}</p>
      <div className="grid max-h-52 grid-cols-8 gap-0.5 overflow-y-auto p-1.5">
        {shown.emojis.map((e) => (
          <button key={e} type="button" aria-label={e} onClick={() => onPick(e)} className="rounded-md text-xl leading-8 hover:bg-stone-100">{e}</button>
        ))}
      </div>
    </div>
  );
}
