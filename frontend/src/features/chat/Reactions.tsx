'use client';
// Emoji reactions on a message: the chips under it (click one to add or take back yours) and the quick picker.
import { useState } from 'react';
import type { ChatPerson, ChatReaction } from './chat';
import { QUICK_REACTIONS } from './emoji';
import EmojiPicker from './EmojiPicker';
import { reactedBy } from './people';

export function ReactionChips({ reactions, meId, people, disabled, onToggle }: {
  reactions: ChatReaction[]; meId: number; people: ChatPerson[]; disabled: boolean; onToggle: (emoji: string) => void;
}) {
  if (reactions.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-1 pb-1 pt-0.5">
      {reactions.map((r) => {
        const mine = r.user_ids.includes(meId);
        return (
          <button
            key={r.emoji} type="button" disabled={disabled} aria-pressed={mine} onClick={() => onToggle(r.emoji)}
            title={`${reactedBy(r.user_ids, meId, people)} reacted with ${r.emoji}`}
            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs tabular-nums ${mine ? 'border-amber-400 bg-amber-50 font-semibold text-amber-800' : 'border-stone-200 bg-white text-slate-600 hover:bg-stone-50'}`}
          >
            <span aria-hidden>{r.emoji}</span>{r.user_ids.length}
            <span className="sr-only"> {r.emoji}{mine ? ', yours' : ''}</span>
          </button>
        );
      })}
    </div>
  );
}

/** The 😊 button in a message's hover bar: opens a row of quick reactions, and ＋ for every emoji.
 *  openTo: the side the menus grow to (my messages' bar is on the left of the chat, so they open to the right). */
export function ReactButton({ onPick, openTo = 'left' }: { onPick: (emoji: string) => void; openTo?: 'left' | 'right' }) {
  const [open, setOpen] = useState(false);
  const [all, setAll] = useState(false);
  const edge = openTo === 'right' ? 'left-0' : 'right-0';
  return (
    <span className="relative">
      <button type="button" aria-label="Add a reaction" aria-expanded={open || all} onClick={() => setOpen(!open)} className="px-1 hover:scale-110">😊</button>
      {open && (
        <span role="menu" className={`absolute ${edge} top-full z-10 mt-1 flex gap-0.5 rounded-full border bg-white px-1.5 py-1 shadow-lg`} onMouseLeave={() => setOpen(false)}>
          {QUICK_REACTIONS.map((e) => (
            <button key={e} type="button" role="menuitem" aria-label={`React with ${e}`} onClick={() => { setOpen(false); onPick(e); }}
              className="rounded-full px-1 text-lg leading-7 hover:scale-125 hover:bg-stone-100">{e}</button>
          ))}
          <button type="button" role="menuitem" aria-label="More emojis" onClick={() => { setOpen(false); setAll(true); }}
            className="rounded-full px-1.5 text-base leading-7 text-slate-500 hover:bg-stone-100">＋</button>
        </span>
      )}
      {all && <EmojiPicker className={`absolute ${edge} top-full mt-1`} onPick={(e) => { setAll(false); onPick(e); }} onClose={() => setAll(false)} />}
    </span>
  );
}
