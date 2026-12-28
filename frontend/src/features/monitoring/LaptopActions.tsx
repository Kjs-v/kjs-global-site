'use client';
// What an admin can do with one laptop in the list: lock it, unlock it, remove it. The monitoring server checks again
// (a linked owner / HR / IT account, never your own laptop) and its reason is shown when it says no.
import { useState } from 'react';
import { useToast } from '@/shared/ui/Toast';
import { api, ApiFailure } from '@/shared/lib/api';
import { pokeUpdates } from '@/shared/lib/updates';
import type { MonitorState } from './monitoring';

type Laptop = { id: number; name: string; hostname: string; state: MonitorState; online: boolean; unlock_request?: { reason_code: string; reason_text: string | null } | null };
const said = (e: unknown) => (e instanceof ApiFailure ? e.body.message : 'Could not save. Try again.');

export default function LaptopActions({ laptop: x, reload }: { laptop: Laptop; reload: () => void }) {
  const toast = useToast();
  const [asking, setAsking] = useState<'lock' | 'unlock' | 'remove' | null>(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const send = (what: 'lock' | 'unlock' | 'remove', done: string) => {
    setBusy(true);
    api<{ approved_requests?: number }>(`/monitoring/laptops/${x.id}/${what}`, { method: 'POST', body: what === 'lock' ? { message: message.trim() || null } : undefined })
      .then((r) => { toast(r?.approved_requests ? `${done}. The waiting unlock request was approved too` : done); setMessage(''); }).catch((e) => toast(said(e), 'error'))
      .finally(() => { setBusy(false); setAsking(null); reload(); pokeUpdates(); }); // also after an error: it may be done already
  };
  const later = (now: string, then: string) => (x.online ? now : `${x.name}'s laptop is offline. It ${then} when it is back online`);
  const cancel = <button className="btn-ghost" disabled={busy} onClick={() => setAsking(null)}>Cancel</button>;
  if (x.state !== 'LOCKED' && asking === 'lock') {
    return (
      <span className="flex min-w-72 flex-wrap items-center gap-2">
        <span className="w-full">{x.name} can&apos;t use this laptop until an admin unlocks it. Unsaved work stays open behind the lock screen.</span>
        <input className="input w-72" maxLength={300} placeholder="Message on the lock screen (optional)" aria-label={`Message on the lock screen of ${x.hostname}`} value={message} onChange={(e) => setMessage(e.target.value)} />
        <button className="btn-dark" disabled={busy} onClick={() => send('lock', later(`${x.name}'s laptop is locking`, 'locks'))}>{busy ? 'Locking...' : 'Yes, lock'}</button>
        {cancel}
      </span>
    );
  }
  const unlock = () => send('unlock', later(`${x.name}'s laptop is unlocking`, 'unlocks'));
  const ask = x.unlock_request;
  if (x.state === 'LOCKED' && ask && asking === 'unlock') {
    return (
      <span className="flex min-w-72 flex-wrap items-center gap-2">
        <span className="w-full">{x.name} is waiting for an answer: {ask.reason_code.replace(/_/g, ' ')}{ask.reason_text ? `: ${ask.reason_text}` : ''}. Unlocking also approves this request.</span>
        <button className="btn-dark" disabled={busy} onClick={unlock}>{busy ? 'Unlocking...' : 'Unlock and approve'}</button>
        {cancel}
      </span>
    );
  }
  if (asking === 'remove') {
    return <span className="flex flex-wrap items-center gap-2">Monitoring stops on it. <button className="btn-dark" disabled={busy} onClick={() => send('remove', 'Laptop removed')}>Yes, remove</button>{cancel}</span>;
  }
  return (
    <span className="flex flex-wrap items-center gap-2">
      {x.state === 'LOCKED'
        ? <button className="btn-dark" disabled={busy} onClick={() => (ask ? setAsking('unlock') : unlock())}>{busy ? 'Unlocking...' : 'Unlock'}</button>
        : <button className="btn-ghost" disabled={busy} onClick={() => setAsking('lock')}>Lock</button>}
      <button className="btn-ghost" disabled={busy} onClick={() => setAsking('remove')}>Remove</button>
    </span>
  );
}
