'use client';
// The KJS Bot button at the bottom right of the portal's pages. It opens the person's own KJS Bot chat in a small
// window: the same chat as on the Chat page. Where it sits: botSpot.ts. Hidden while chat or the bot is switched off.
// Its layer is just under the top bar's (z-20), so dialogs, pop-ups, the phone menu and the bell's and account's lists
// all show over it: it must never cover their buttons.
import { usePathname } from 'next/navigation';
import { useEffect, useRef, useState, type ComponentType } from 'react';
import type { Me } from '@/shared/lib/api';
import { onGuideStart } from '@/shared/lib/guide';
import { canSee } from '@/shared/lib/modules';
import LoadError from '@/shared/ui/LoadError';
import Loading from '@/shared/ui/Loading';
import { botSpot } from './botSpot';

type PanelProps = { me: Me; takeFocus: boolean; onClose: () => void };
let Loaded: ComponentType<PanelProps> | null = null;

/** The window's inside, loaded on the first click so other pages don't carry the chat's code. Not next/dynamic: a
 *  failed download (offline, or a deploy removed the old file) would replace the whole portal, and any half-filled
 *  form, with the error page. Here it is an error inside the window, with Try again. */
function LazyPanel(props: PanelProps) {
  const [Panel, setPanel] = useState(() => Loaded);
  const [failed, setFailed] = useState(false);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    if (Loaded) return;
    let gone = false;
    import('./BotPanel').then(
      (m) => { Loaded = m.default; if (!gone) setPanel(() => m.default); },
      () => { if (!gone) setFailed(true); },
    );
    return () => { gone = true; };
  }, [tries]);
  if (Panel) return <Panel {...props} />;
  return (
    <>
      <button type="button" onClick={props.onClose} aria-label="Close KJS Bot" className="m-2 flex h-9 w-9 items-center justify-center self-end rounded-lg text-slate-600 hover:bg-stone-100">
        <span aria-hidden>✕</span>
      </button>
      {failed
        ? <LoadError error="Check your connection. If it goes on, reload the page." onRetry={() => { setFailed(false); setTries((n) => n + 1); }} className="m-3" />
        : <Loading />}
    </>
  );
}

// Whose window is open: kept while moving between /employee and /admin (the frame is made again there), but never
// for the next person who logs in
let openFor: number | null = null;

export default function BotButton({ me }: { me: Me }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(openFor === me.id);
  const [clickedOpen, setClickedOpen] = useState(false); // opened by a click here, not kept open from the last page
  const button = useRef<HTMLButtonElement>(null);
  const spot = botSpot(pathname);

  function show(want: boolean) {
    openFor = want ? me.id : null;
    setClickedOpen(want);
    setOpen(want);
  }
  // "Show me" moves to the form's page without a link: the same on a phone
  useEffect(() => onGuideStart(() => {
    if (!window.matchMedia('(max-width: 639px)').matches) return;
    openFor = null;
    setOpen(false);
  }), []);
  function close() {
    show(false);
    requestAnimationFrame(() => button.current?.focus());
  }
  // On a phone the window covers the page: following a link in it closes it, so the page shows. On the click, not
  // on the address: a link may change only the ?query, or move to /admin, where this button is made again
  function clicked(e: React.MouseEvent) {
    const a = (e.target as Element).closest('a[href]');
    if (a && a.getAttribute('target') !== '_blank' && window.matchMedia('(max-width: 639px)').matches) show(false);
  }

  if (spot === 'none' || !canSee(me, 'chat') || !canSee(me, 'bot')) return null;
  const bottom = spot === 'above-bar' ? 'bottom-20' : 'bottom-4';
  if (open)
    return (
      <section
        role="dialog" aria-label="KJS Bot" onClick={clicked}
        onKeyDown={(e) => {
          // Not while a small menu inside is open (emojis: Escape closes only that one), nor with text typed in a box
          // (a question, an edit): closing would lose it
          if ((e.target as Partial<HTMLTextAreaElement>).value) return;
          if (e.key === 'Escape' && !e.defaultPrevented && !e.currentTarget.querySelector('[aria-expanded="true"]')) close();
        }}
        className={`fixed inset-x-2 top-14 bottom-2 z-[19] flex select-text flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl print:hidden sm:inset-x-auto sm:right-4 sm:top-auto sm:h-[min(36rem,calc(100dvh-9rem))] sm:w-96 ${spot === 'above-bar' ? 'sm:bottom-20' : 'sm:bottom-4'}`}
      >
        <LazyPanel me={me} takeFocus={clickedOpen} onClose={close} />
      </section>
    );
  return (
    <button
      ref={button} type="button" onClick={() => show(true)} aria-label="Open KJS Bot" title="KJS Bot"
      className={`fixed right-4 ${bottom} z-[19] flex h-12 w-12 items-center justify-center rounded-full bg-ink text-2xl shadow-lg ring-2 ring-gold/70 transition-transform hover:scale-105 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gold motion-reduce:transition-none print:hidden`}
    >
      <span aria-hidden>🤖</span>
    </button>
  );
}
