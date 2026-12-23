'use client';
// The KJS Bot button at the bottom right of the portal's pages. It opens the person's own KJS Bot chat in a small
// window: the same chat as on the Chat page. Where it sits: botSpot.ts. Hidden while chat or the bot is switched off.
// Under dialogs, the phone menu and pop-ups on purpose: it must never cover their buttons.
import dynamic from 'next/dynamic';
import { usePathname } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';
import type { Me } from '@/shared/lib/api';
import { canSee } from '@/shared/lib/modules';
import Loading from '@/shared/ui/Loading';
import { botSpot } from './botSpot';

// Loaded on the first click, so other pages don't carry the chat's code
const BotPanel = dynamic(() => import('./BotPanel'), { ssr: false, loading: () => <Loading /> });

// Whose window is open: kept while moving between /employee and /admin (the frame is made again there), but never
// for the next person who logs in
let openFor: number | null = null;

export default function BotButton({ me }: { me: Me }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(openFor === me.id);
  const button = useRef<HTMLButtonElement>(null);
  const wasAt = useRef(pathname);
  const spot = botSpot(pathname);

  function show(want: boolean) {
    openFor = want ? me.id : null;
    setOpen(want);
  }
  function close() {
    show(false);
    requestAnimationFrame(() => button.current?.focus());
  }
  // On a phone the window covers the page: following a link in it closes it, so the page shows
  useEffect(() => {
    if (wasAt.current === pathname) return;
    wasAt.current = pathname;
    if (window.matchMedia('(max-width: 639px)').matches) {
      openFor = null;
      setOpen(false);
    }
  }, [pathname]);

  if (spot === 'none' || !canSee(me, 'chat') || !canSee(me, 'bot')) return null;
  const bottom = spot === 'above-bar' ? 'bottom-20' : 'bottom-4';
  if (open)
    return (
      <section
        role="dialog" aria-label="KJS Bot"
        onKeyDown={(e) => {
          // Not while a small menu inside is open (emojis): Escape closes only that one
          if (e.key === 'Escape' && !e.defaultPrevented && !e.currentTarget.querySelector('[aria-expanded="true"]')) close();
        }}
        className={`fixed inset-x-2 top-14 bottom-2 z-[45] flex select-text flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl print:hidden sm:inset-x-auto sm:right-4 sm:top-auto sm:h-[min(36rem,calc(100dvh-9rem))] sm:w-96 ${spot === 'above-bar' ? 'sm:bottom-20' : 'sm:bottom-4'}`}
      >
        <BotPanel me={me} onClose={close} />
      </section>
    );
  return (
    <button
      ref={button} type="button" onClick={() => show(true)} aria-label="Open KJS Bot" title="KJS Bot"
      className={`fixed right-4 ${bottom} z-[25] flex h-12 w-12 items-center justify-center rounded-full bg-ink text-2xl shadow-lg ring-2 ring-gold/70 transition-transform hover:scale-105 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gold motion-reduce:transition-none print:hidden`}
    >
      <span aria-hidden>🤖</span>
    </button>
  );
}
