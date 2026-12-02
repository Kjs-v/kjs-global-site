'use client';
// The message next to a form. A confirmation goes away by itself; an error stays until the next try, so it can be
// read and acted on. `keep`: a result worth studying (an import's skipped rows) stays too.
import { useEffect, useState } from 'react';
import { briefMs } from '@/shared/lib/brief';
import { useMe } from '@/shells/portal/PortalShell';

type Message = { ok: boolean; text: string };

export function Msg({ msg, keep = false }: { msg: Message | null; keep?: boolean }) {
  const seconds = useMe()?.limits?.confirm_seconds;
  const [gone, setGone] = useState<Message | null>(null); // the one that had its time; a new "Saved." is another one
  useEffect(() => {
    if (!msg?.ok || keep) return;
    const t = setTimeout(() => setGone(msg), briefMs(msg.text, seconds));
    return () => clearTimeout(t);
  }, [msg, keep, seconds]);
  if (!msg || gone === msg) return null;
  return <p role={msg.ok ? 'status' : 'alert'} className={`rounded p-2 text-sm ${msg.ok ? 'bg-emerald-50 text-emerald-800' : 'bg-red-50 text-red-700'}`}>{msg.text}</p>;
}
