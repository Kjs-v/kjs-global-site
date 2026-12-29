'use client';
// The announcements already sent: how many have read each one, and (opened) who has and who has not.
import { useState, type Dispatch, type SetStateAction } from 'react';
import { Button, Card, Chip, fmtIST } from '@/shared/ui/ui';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import Loading from '@/shared/ui/Loading';
import { useLoad } from '@/shared/lib/use-load';
import { announcementsApi, type AnnouncementsPageData, type Person, type Sent } from './api';
import { progress } from './values';

export default function PastAnnouncements({ data, setData }: {
  data: AnnouncementsPageData; setData: Dispatch<SetStateAction<AnnouncementsPageData | null>>;
}) {
  const [open, setOpen] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  async function older() {
    setBusy(true);
    setErr('');
    try {
      const next = await announcementsApi.page(data.items.at(-1)?.id);
      setData((now) => now && { ...now, items: [...now.items, ...next.items], more: next.more });
    } catch (x) {
      setErr(errorText(x));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Sent">
      {data.items.length === 0 && <p className="text-sm text-portal-muted">Nothing sent yet.</p>}
      <ul className="divide-y divide-portal-line">
        {data.items.map((s) => (
          <li key={s.id} className="py-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="break-words font-semibold text-portal-ink">{s.title}</p>
                <p className="text-xs text-portal-muted">{fmtIST(s.sent_at)} · {s.sender ?? 'Someone who left'} · {s.email ? 'Bell and email' : 'Bell only'}</p>
                <p className="mt-1 text-sm text-portal-text">{progress(s)}</p>
              </div>
              <Button size="sm" aria-expanded={open === s.id} onClick={() => setOpen(open === s.id ? null : s.id)}>
                {open === s.id ? 'Close' : 'Who has read it'}
              </Button>
            </div>
            {open === s.id && <People sent={s} />}
          </li>
        ))}
      </ul>
      {err && <p role="alert" className="mt-3 text-sm text-red-700">{err}</p>}
      {data.more && <Button className="mt-3" onClick={older} disabled={busy}>{busy ? 'Loading…' : 'Show older'}</Button>}
    </Card>
  );
}

function People({ sent }: { sent: Sent }) {
  const { data, error, load } = useLoad<Person[]>(`/announcements/${sent.id}/people`);
  if (error) return <LoadError error={error} onRetry={load} className="mt-3" />;
  if (!data) return <Loading />;
  return (
    <ul className="mt-3 max-h-80 space-y-2 overflow-y-auto rounded-xl border border-portal-line p-3 text-sm">
      {data.map((p) => (
        <li key={p.id} className="flex flex-wrap items-center justify-between gap-2">
          <span className="min-w-0 break-words">{p.name}</span>
          {p.acked_at ? <Chip tone="ok">Confirmed {fmtIST(p.acked_at)}</Chip>
            : p.read_at ? <Chip tone={sent.kind === 'ack' ? 'warn' : 'ok'}>Opened {fmtIST(p.read_at)}</Chip>
              : <Chip>Not opened</Chip>}
        </li>
      ))}
    </ul>
  );
}
