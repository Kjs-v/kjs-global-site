'use client';
// A ticket's links (shown on both tickets: "blocks" here is "blocked by" there), a small picture of them, and the
// chat under them. No reason asked. Clicking a linked ticket opens it.
import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import { Button, Chip, fmtIST } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import { useDraft } from '@/shared/lib/useDraft';
import DraftNote from '@/shared/ui/DraftNote';
import { LINK_WORDS, ringPoints, type LinkKind, type LinkMessage, type TicketLinkRow, type TicketSettings } from './tickets';
import StatusChip from './StatusChip';

const W = 360, H = 240;

export default function Links({ ticketId, label, prefix, settings, w, onOpen, onChanged }: {
  ticketId: number; label: string; prefix: string; settings: TicketSettings; w: (x: string) => string; onOpen: (id: number) => void;
  onChanged: () => void; // a link added or removed: the panel reloads its Activity
}) {
  const max = useMe().limits?.ticket_body_max ?? 5000;
  const [links, setLinks] = useState<TicketLinkRow[] | null>(null);
  const [chat, setChat] = useState<LinkMessage[] | null>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const [ref, setRef] = useState('');
  const [kind, setKind] = useState<LinkKind>('relates');
  const [text, setText] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  // What was typed is kept for draft_hours: the link being added, and the message
  const linkNow = useMemo(() => ({ ref, kind }), [ref, kind]);
  const linkDraft = useDraft(`ticket-link-${ticketId}`, linkNow, (v) => { setRef(v.ref); setKind(v.kind); });
  const chatDraft = useDraft(`ticket-link-chat-${ticketId}`, text, setText);

  const load = useCallback(() => {
    setLoadErr(null);
    api<TicketLinkRow[]>(`/tickets/${ticketId}/links`).then(setLinks).catch(setLoadErr);
    api<LinkMessage[]>(`/tickets/${ticketId}/link-messages`).then(setChat).catch(setLoadErr);
  }, [ticketId]);
  useEffect(load, [load]);

  async function run(fn: () => Promise<void>, fallback: string) {
    setBusy(true);
    setErr('');
    try { await fn(); } catch (e) { setErr(errorText(e, fallback)); } finally { setBusy(false); }
  }

  const add = (e: React.FormEvent) => {
    e.preventDefault();
    if (!ref.trim()) return setErr(`Write the other ticket's number, like ${prefix}12.`);
    run(async () => {
      setLinks(await api<TicketLinkRow[]>(`/tickets/${ticketId}/links`, { method: 'POST', body: { ticket: ref, kind } }));
      linkDraft.clear();
      setRef('');
      setKind('relates'); // back to how it started, or the empty box would count as a draft (PR #143 review)
      onChanged();
    }, 'Could not link. Check the number and try again.');
  };
  const unlink = (other: number) => run(async () => {
    setLinks(await api<TicketLinkRow[]>(`/tickets/${ticketId}/links/${other}`, { method: 'DELETE' }));
    onChanged();
  }, 'Could not remove the link.');
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    run(async () => {
      const m = await api<LinkMessage>(`/tickets/${ticketId}/link-messages`, { method: 'POST', body: { body: text } });
      setChat((c) => [...(c ?? []), m]);
      chatDraft.clear();
      setText('');
    }, 'Could not send.');
  };

  const pts = ringPoints(links?.length ?? 0, W / 2, H / 2, 90);
  const color = (k: LinkKind) => (k === 'relates' ? '#94a3b8' : k === 'blocks' ? '#b42318' : '#b54708');

  return (
    <div className="space-y-5">
      {loadErr != null && <LoadError error={loadErr} onRetry={load} />}
      <DraftNote draft={linkDraft} />
      <form onSubmit={add} className="flex flex-wrap items-end gap-2">
        <div><label className="label" htmlFor="ln-kind">{w('This ticket')}</label>
          <select id="ln-kind" value={kind} onChange={(e) => setKind(e.target.value as LinkKind)} className="input w-auto">
            {(Object.keys(LINK_WORDS) as LinkKind[]).map((k) => <option key={k} value={k}>{w(LINK_WORDS[k])}</option>)}
          </select>
        </div>
        <div><label className="label" htmlFor="ln-ref">{w('Ticket')}</label>
          <input id="ln-ref" value={ref} onChange={(e) => setRef(e.target.value)} maxLength={40} placeholder={`${prefix}12`} className="input w-36" />
        </div>
        <Button type="submit" variant="primary" disabled={busy}>{w('Link')}</Button>
      </form>
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}

      {links === null && loadErr == null && <Loading />}
      {links?.length === 0 && <p className="text-sm text-slate-500">{w('No links yet.')}</p>}
      {links && links.length > 0 && (
        <>
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full max-w-md rounded-lg border border-slate-200 bg-slate-50" role="img" aria-label={`${label} and its ${links.length} linked tickets`}>
            {links.map((l, i) => <line key={l.other_id} x1={W / 2} y1={H / 2} x2={pts[i].x} y2={pts[i].y} stroke={color(l.kind)} strokeWidth={2} strokeDasharray={l.kind === 'relates' ? '4 4' : undefined} />)}
            <g><rect x={W / 2 - 42} y={H / 2 - 14} width={84} height={28} rx={8} fill="#0b1220" /><text x={W / 2} y={H / 2 + 4} textAnchor="middle" fontSize="12" fill="#f7c76a" fontFamily="monospace">{label}</text></g>
            {links.map((l, i) => (
              <g key={l.other_id} className="cursor-pointer" onClick={() => onOpen(l.other_id)}>
                <rect x={pts[i].x - 40} y={pts[i].y - 13} width={80} height={26} rx={8} fill="white" stroke={color(l.kind)} />
                <text x={pts[i].x} y={pts[i].y + 4} textAnchor="middle" fontSize="11" fill="#0f172a" fontFamily="monospace">{l.label}</text>
              </g>
            ))}
          </svg>
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
            {links.map((l) => (
              <li key={l.other_id} className="flex items-center gap-2 px-3 py-2 text-sm">
                <Chip tone={l.kind === 'relates' ? 'plain' : 'warn'}>{w(LINK_WORDS[l.kind])}</Chip>
                <button onClick={() => onOpen(l.other_id)} className="font-mono text-xs font-semibold hover:underline">{l.label}</button>
                <span className="min-w-0 flex-1 truncate">{l.title}</span>
                <StatusChip settings={settings} status={l.status} w={w} />
                <Button size="sm" variant="danger" disabled={busy} aria-label={`Remove link to ${l.label}`} onClick={() => unlink(l.other_id)}>✕</Button>
              </li>
            ))}
          </ul>
        </>
      )}

      <section className="space-y-2">
        <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">{w('Link chat')}</h3>
        {chat?.length === 0 && <p className="text-sm text-slate-500">{w('No messages yet.')}</p>}
        <ol className="max-h-64 space-y-2 overflow-y-auto">
          {chat?.map((m) => (
            <li key={m.id} className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
              <div className="text-xs text-slate-500"><b className="text-portal-ink">{m.author?.name || '—'}</b> · {fmtIST(m.created_at)}</div>
              <p className="whitespace-pre-wrap">{m.body}</p>
            </li>
          ))}
        </ol>
        <DraftNote draft={chatDraft} />
        <form onSubmit={send} className="flex gap-2">
          <input aria-label={w('Message')} value={text} onChange={(e) => setText(e.target.value)} maxLength={max} className="input flex-1" placeholder={w('Write about these links…')} />
          <Button type="submit" disabled={busy || !text.trim()}>{w('Send')}</Button>
        </form>
      </section>
    </div>
  );
}
