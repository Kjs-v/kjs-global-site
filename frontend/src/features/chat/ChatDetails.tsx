'use client';
import { useEffect, useState } from 'react';
import { api, type Colleague, type Me } from '@/shared/lib/api';
import type { ChatChannel, ChatPerson } from './chat';
import { errorText } from '@/shared/ui/LoadError';
import Avatar from './Avatar';
import type { Presence } from './people';

/** People in the chat: add people, leave, archive (what you may do depends on the chat; the API checks too). */
export default function Details({ me, chat, people, presence, onChanged, onPerson }: {
  me: Me; chat: ChatChannel; people: ChatPerson[]; presence: Record<number, Presence>; onChanged: () => void;
  onPerson: (userId: number) => void;
}) {
  const [colleagues, setColleagues] = useState<Colleague[]>([]);
  const [add, setAdd] = useState('');
  const [err, setErr] = useState('');
  const owner = chat.my_role === 'owner';
  const canAdd = !chat.archived && (chat.kind === 'group' || owner);

  useEffect(() => {
    if (canAdd) api<Colleague[]>('/employee/colleagues').then(setColleagues).catch(() => undefined);
  }, [canAdd]);

  async function act(call: () => Promise<unknown>) {
    setErr('');
    try {
      await call();
      onChanged();
    } catch (e) {
      setErr(errorText(e, 'Could not save.'));
    }
  }
  const notIn = colleagues.filter((c) => !people.some((p) => p.id === c.id));

  return (
    <div className="space-y-2 border-b bg-stone-50 px-3 py-2 text-sm">
      <ul className="flex flex-wrap gap-1">
        {people.map((p) => (
          <li key={p.id} className="flex items-center gap-1.5 rounded-full border bg-white py-0.5 pl-0.5 pr-2 text-xs">
            <button type="button" onClick={() => onPerson(p.id)} className="flex items-center gap-1.5 hover:underline">
              <Avatar id={p.id} name={p.name} size="sm" presence={p.id === me.id ? undefined : presence[p.id]} />
              {p.name}
            </button>{p.role === 'owner' && <span className="text-slate-400"> · owner</span>}
            {owner && p.id !== me.id && !chat.archived && (
              <button type="button" aria-label={`Remove ${p.name}`} onClick={() => act(() => api(`/chat/channels/${chat.id}/members/${p.id}`, { method: 'DELETE' }))} className="ml-1 text-slate-400 hover:text-red-600">✕</button>
            )}
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-2">
        {canAdd && notIn.length > 0 && (
          <>
            <select value={add} onChange={(e) => setAdd(e.target.value)} className="input w-auto py-1" aria-label="Add someone">
              <option value="">Add someone…</option>
              {notIn.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <button type="button" disabled={!add} onClick={() => act(() => api(`/chat/channels/${chat.id}/members`, { method: 'POST', body: { user_ids: [Number(add)] } }).then(() => setAdd('')))} className="btn-ghost px-3 py-1">Add</button>
          </>
        )}
        {owner && (
          <button type="button" onClick={() => act(() => api(`/chat/channels/${chat.id}`, { method: 'PATCH', body: { archived: !chat.archived } }))} className="btn-ghost px-3 py-1">
            {chat.archived ? 'Un-archive' : 'Archive'}
          </button>
        )}
        {!chat.archived && (
          <button type="button" onClick={() => act(() => api(`/chat/channels/${chat.id}/members/${me.id}`, { method: 'DELETE' }))} className="btn-ghost px-3 py-1 text-red-600">Leave</button>
        )}
      </div>
      {err && <p role="alert" className="text-xs text-red-600">{err}</p>}
    </div>
  );
}

