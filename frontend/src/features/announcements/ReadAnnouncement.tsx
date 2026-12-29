'use client';
// One announcement, opened from the bell, the email or the KJS Bot chat. Opening it counts as read (only for people it
// was sent to); one that asks for it also has the "I have read this" button.
import { useEffect, useState } from 'react';
import { useLoad } from '@/shared/lib/use-load';
import { pokeUpdates } from '@/shared/lib/updates';
import { Button, Card, Chip, fmtIST } from '@/shared/ui/ui';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import Loading from '@/shared/ui/Loading';
import { announcementsApi, type Announcement } from './api';

export default function ReadAnnouncement({ id }: { id: string }) {
  const { data: a, setData, error, load } = useLoad<Announcement>(`/announcements/${encodeURIComponent(id)}`);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  const unread = a?.for_me && !a.read_at ? a.id : null;
  useEffect(() => {
    if (unread === null) return;
    // Not saved (a cut connection): nothing to show the reader; opening it again counts
    announcementsApi.read(unread).then((got) => { setData(got); return pokeUpdates(); }).catch(() => undefined);
  }, [unread, setData]);

  if (error) return <LoadError error={error} onRetry={load} />;
  if (!a) return <Loading />;

  async function ack() {
    if (!a || busy) return;
    setBusy(true);
    setErr('');
    try {
      setData(await announcementsApi.ack(a.id));
      void pokeUpdates();
    } catch (x) {
      setErr(errorText(x, 'Could not save. Please try again.'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl">
      <Card>
        <p className="text-xs text-portal-muted">Announcement · {a.sender ?? 'KJS India'} · {fmtIST(a.sent_at)}</p>
        <h1 className="mt-1 break-words text-2xl font-bold text-portal-ink">{a.title}</h1>
        <p className="mt-4 whitespace-pre-wrap break-words text-portal-text">{a.body}</p>
        {a.for_me && a.kind === 'ack' && (
          <div className="mt-6">
            {a.acked_at
              ? <Chip tone="ok">You confirmed this on {fmtIST(a.acked_at)}</Chip>
              : <Button variant="primary" onClick={ack} disabled={busy}>{busy ? 'Saving…' : 'I have read this'}</Button>}
            {err && <p role="alert" className="mt-2 text-sm text-red-700">{err}</p>}
          </div>
        )}
        {a.for_me && <p className="mt-6 border-t border-portal-line pt-3 text-xs text-portal-muted">The sender can see your name and whether you have {a.kind === 'ack' ? 'opened and confirmed' : 'read'} this.</p>}
      </Card>
    </div>
  );
}
