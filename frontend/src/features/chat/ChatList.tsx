'use client';
// Left column of the chat page: a search box, channels, then direct messages and group chats. Each row shows the
// chat's icon (a DM: the person, with their status dot), its last message and time, and the unread count.
// Searching also lists colleagues you have no direct message with yet: one click starts one.
import { useState, type ReactNode } from 'react';
import { api, type Colleague } from '@/shared/lib/api';
import type { ChatChannel } from './chat';
import Avatar, { ChatIcon } from './Avatar';
import { matches, whenShort, type Presence } from './people';
import { filesText } from './files';
import { Icon } from '@/shared/ui/icons';

type Props = {
  chats: ChatChannel[]; activeId: number | null; meId: number; presence: Record<number, Presence>;
  typingIn: (channelId: number) => number[]; // who is typing there now
  onSelect: (id: number) => void; onNew: () => void; onOpenDm: (userId: number) => void;
};

function preview(c: ChatChannel, meId: number): { text: string; italic: boolean } {
  const last = c.last;
  if (!last) return { text: c.kind === 'channel' && c.description ? c.description : 'No messages yet', italic: true };
  if (last.deleted) return { text: 'Message deleted', italic: true };
  const who = last.sender_id === meId ? 'You: ' : c.kind === 'dm' || c.kind === 'bot' ? '' : `${last.sender_name.split(' ')[0]}: `;
  return { text: who + (last.text || (last.files ? filesText(last.files) : '')), italic: false };
}

function Row({ c, active, meId, presence, typing, onSelect }: {
  c: ChatChannel; active: boolean; meId: number; presence?: Presence; typing: boolean; onSelect: (id: number) => void;
}) {
  const unread = c.unread ?? 0;
  const bold = unread > 0 && !c.muted;
  const p = preview(c, meId);
  return (
    <button
      type="button"
      onClick={() => onSelect(c.id)}
      aria-current={active ? 'true' : undefined}
      className={`flex w-full items-center gap-3 rounded-xl px-2 py-2 text-left transition-colors ${active ? 'bg-white shadow-[inset_3px_0_0_rgb(var(--portal-gold)),0_1px_3px_rgb(16_24_40/0.08)]' : 'hover:bg-stone-100'} ${c.archived ? 'opacity-60' : ''}`}
    >
      <ChatIcon kind={c.kind} title={c.title} dmUser={c.dm_user} presence={presence} />
      <span className="min-w-0 flex-1">
        <span className="flex items-baseline gap-2">
          <span className={`flex-1 truncate text-sm ${bold || active ? 'font-semibold text-slate-900' : 'text-slate-800'}`}>
            {c.kind === 'channel' ? `# ${c.title}` : c.title}
          </span>
          {c.last && <span className={`shrink-0 text-[11px] ${bold ? 'font-semibold text-red-600' : 'text-slate-400'}`}>{whenShort(c.last.at)}</span>}
        </span>
        <span className="flex items-center gap-2">
          {typing ? (
            <span className="flex-1 truncate text-xs italic text-emerald-600">typing…</span>
          ) : (
            <span className={`flex-1 truncate text-xs ${p.italic ? 'italic text-slate-400' : bold ? 'font-medium text-slate-700' : 'text-slate-500'}`}>
              {c.archived ? 'Archived' : p.text}
            </span>
          )}
          {c.muted && <span className="text-[10px] text-slate-400" title="Muted">🔕</span>}
          {unread > 0 && (
            <span className={`min-w-[20px] rounded-full px-1.5 text-center text-[11px] font-bold leading-5 ${c.muted ? 'bg-stone-200 text-slate-600' : 'bg-red-600 text-white'}`}>
              {unread > 99 ? '99+' : unread}
              <span className="sr-only"> unread</span>
            </span>
          )}
        </span>
      </span>
    </button>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="px-2 pb-1.5 text-xs font-semibold text-slate-500">{title}</h2>
      <div className="space-y-0.5">{children}</div>
    </section>
  );
}

export default function ChatList({ chats, activeId, meId, presence, typingIn, onSelect, onNew, onOpenDm }: Props) {
  const [query, setQuery] = useState('');
  const [colleagues, setColleagues] = useState<Colleague[] | null>(null);
  const loadColleagues = () => {
    if (colleagues === null) api<Colleague[]>('/employee/colleagues').then(setColleagues).catch(() => setColleagues([]));
  };

  const q = query.trim();
  const shown = q ? chats.filter((c) => matches(q, `${c.title} ${c.name} ${c.dm_user?.name ?? ''}`)) : chats;
  const channels = shown.filter((c) => c.kind === 'channel');
  const people = shown.filter((c) => c.kind !== 'channel');
  const haveDm = new Set(chats.filter((c) => c.kind === 'dm' && c.dm_user).map((c) => c.dm_user!.id));
  const newPeople = q ? (colleagues ?? []).filter((p) => p.id !== meId && !haveDm.has(p.id) && matches(q, p.name)).slice(0, 8) : [];
  const row = (c: ChatChannel) => (
    <Row key={c.id} c={c} active={c.id === activeId} meId={meId} presence={c.dm_user ? presence[c.dm_user.id] : undefined}
      typing={typingIn(c.id).length > 0} onSelect={onSelect} />
  );

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between px-4 pb-3 pt-4">
        <h1 className="text-xl font-bold tracking-tight text-slate-900">Chat</h1>
        <button type="button" onClick={onNew} aria-label="New chat or channel" title="New chat or channel" className="btn-gold h-9 w-9 rounded-xl p-0 shadow-sm">
          <Icon name="plus" className="h-4 w-4" />
        </button>
      </div>
      <div className="border-b border-slate-200 px-4 pb-3">
        <label className="relative block">
          <span className="sr-only">Search chats and people</span>
          <Icon name="search" className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search" value={query} onChange={(e) => setQuery(e.target.value)} onFocus={loadColleagues}
            onKeyDown={(e) => e.key === 'Escape' && setQuery('')}
            placeholder="Search chats and people" className="input rounded-xl py-2 pl-8 text-sm"
          />
        </label>
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto px-2 py-3">
        {(!q || channels.length > 0) && (
          <Section title="Channels">
            {channels.length === 0 && <p className="px-2 text-xs text-slate-400">No channels yet.</p>}
            {channels.map(row)}
          </Section>
        )}
        {(!q || people.length > 0) && (
          <Section title="Direct messages">
            {people.length === 0 && <p className="px-2 text-xs text-slate-400">No chats yet. Press + to start one.</p>}
            {people.map(row)}
          </Section>
        )}
        {newPeople.length > 0 && (
          <Section title="Start a chat">
            {newPeople.map((p) => (
              <button key={p.id} type="button" onClick={() => { setQuery(''); onOpenDm(p.id); }}
                className="flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left text-sm text-slate-800 hover:bg-stone-100">
                <Avatar id={p.id} name={p.name} presence={presence[p.id]} />
                <span className="flex-1 truncate">{p.name}</span>
              </button>
            ))}
          </Section>
        )}
        {q && shown.length === 0 && newPeople.length === 0 && (
          <p className="px-2 py-6 text-center text-sm text-slate-400">{colleagues === null ? 'Searching…' : `Nothing matches “${q}”.`}</p>
        )}
      </div>
    </div>
  );
}
