'use client';
// Ctrl K (⌘K on a Mac) quick find: type part of a page's name, Enter opens it. Only the pages this person may open
// (navFor, the menu's own rules). A native <dialog>: it keeps the focus inside and Escape closes it.
import { useLeaveRouter } from '@/shared/lib/useLeaveRouter';
import { useEffect, useId, useMemo, useRef, useState } from 'react';
import type { Me } from '@/shared/lib/api';
import { Icon } from '@/shared/ui/icons';
import { navFor } from './nav';
import { findPlaces, placesOf } from './quick-find';
import { useNoBoards } from './useNoBoards';

/** Opens on Ctrl K / ⌘K anywhere in the portal, or from `openRef` (the sidebar's "Find a page" button). */
export default function QuickFind({ me, openRef, onOpen, onClose }: {
  me: Me; openRef?: React.MutableRefObject<(() => void) | null>;
  onOpen?: () => void; // the shell closes the phone menu
  onClose?: () => void; // and puts the focus back somewhere reachable
}) {
  const box = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const router = useLeaveRouter();
  const [text, setText] = useState('');
  const [at, setAt] = useState(0);
  const id = useId();
  const downOnBackdrop = useRef(false);
  const noBoards = useNoBoards(me.id);
  const places = useMemo(() => placesOf(navFor(me, noBoards)), [me, noBoards]);
  const found = findPlaces(places, text);

  const open = () => {
    if (!box.current || box.current.open) return;
    // Not over another popup (Log out, Report a problem): Enter here would leave that one open behind a new page
    if (document.querySelector('dialog[open]')) return;
    onOpen?.();
    setText(''); setAt(0);
    box.current.showModal();
    input.current?.focus();
  };
  useEffect(() => {
    if (openRef) openRef.current = open;
    const key = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === 'k') {
        e.preventDefault(); // the browser's own Ctrl K (search bar) would take it otherwise
        open();
      }
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  });

  function go(href: string) {
    box.current?.close();
    router.push(href); // a half-filled form: "Leave anyway?" first (useLeaveRouter)
  }
  function onKey(e: React.KeyboardEvent) {
    if (e.nativeEvent.isComposing) return; // Enter that finishes typing a Hindi / IME word is not "open"
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (found.length) setAt((a) => (a + (e.key === 'ArrowDown' ? 1 : -1) + found.length) % found.length);
    } else if (e.key === 'Enter' && found[at]) {
      e.preventDefault();
      go(found[at].href);
    }
  }

  const list = `${id}-list`;
  return (
    <dialog ref={box} aria-label="Find a page" onClose={onClose}
      // A click on the dim backdrop closes it, but not a text selection that ends there
      onMouseDown={(e) => { downOnBackdrop.current = e.target === box.current; }}
      onClick={(e) => { if (downOnBackdrop.current && e.target === box.current) box.current?.close(); }}
      className="mt-[12vh] w-[calc(100vw-2rem)] max-w-lg rounded-2xl p-0 shadow-2xl backdrop:bg-slate-900/40">
      <div className="flex items-center gap-2 border-b border-slate-200 px-4">
        <Icon name="search" className="h-4 w-4 shrink-0 text-slate-400" />
        <input ref={input} value={text} onChange={(e) => { setText(e.target.value); setAt(0); }} onKeyDown={onKey}
          role="combobox" aria-expanded aria-controls={list} aria-autocomplete="list"
          aria-activedescendant={found[at] ? `${id}-${at}` : undefined} aria-label="Page name"
          placeholder="Find a page, e.g. holidays" className="min-w-0 flex-1 py-3.5 text-base outline-none md:text-sm" />
        <kbd className="hidden rounded border border-slate-300 px-1.5 text-[11px] text-slate-500 sm:inline">Esc</kbd>
      </div>
      {found.length === 0 && <p role="status" className="px-3 py-6 text-center text-sm text-slate-500">No page called “{text.trim()}”.</p>}
      <ul id={list} role="listbox" aria-label="Pages" className="max-h-[50vh] overflow-y-auto p-2 empty:hidden">
        {found.map((p, i) => (
          <li key={p.href} id={`${id}-${i}`} role="option" aria-selected={i === at}
            onMouseMove={() => setAt(i)} onClick={() => go(p.href)}
            className={`flex cursor-pointer items-center justify-between gap-3 rounded-lg px-3 py-2 text-sm ${i === at ? 'bg-amber-50 text-slate-900' : 'text-slate-700'}`}>
            <span className="font-medium">{p.label}</span>
            <span className="text-xs text-slate-500">{p.group}</span>
          </li>
        ))}
      </ul>
    </dialog>
  );
}
