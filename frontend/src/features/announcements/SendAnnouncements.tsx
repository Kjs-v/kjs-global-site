'use client';
// Admin > Announcements (announcements.send): write one message for all staff, look at it, send it; below, the past ones.
import { useEffect, useRef, useState } from 'react';
import { newRequestId } from '@/shared/lib/logger';
import { setUnsaved } from '@/shared/lib/leave-guard';
import { useLoad } from '@/shared/lib/use-load';
import { Button, Card, PageTitle, Segmented, Switch } from '@/shared/ui/ui';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import Loading from '@/shared/ui/Loading';
import { useToast } from '@/shared/ui/Toast';
import { announcementsApi, type AnnouncementsPageData, type Draft, type Kind } from './api';
import PastAnnouncements from './PastAnnouncements';
import { peopleWord, problem } from './values';

const EMPTY: Draft = { title: '', body: '', kind: 'read', email: true };
const KINDS: { key: Kind; label: string }[] = [{ key: 'read', label: 'Just read' }, { key: 'ack', label: '"I have read this" button' }];
const newKey = () => `${newRequestId()}-${newRequestId()}`;

export default function SendAnnouncements() {
  const toast = useToast();
  const { data, setData, error, load } = useLoad<AnnouncementsPageData>('/announcements');
  const [d, setD] = useState<Draft>(EMPTY);
  const [preview, setPreview] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  // One key per message, kept until it is sent: pressing Send again after a lost answer never sends it twice
  const key = useRef('');

  const dirty = !!(d.title.trim() || d.body.trim());
  useEffect(() => {
    setUnsaved('announcement', dirty);
    return () => setUnsaved('announcement', false);
  }, [dirty]);

  if (error && !data) return <LoadError error={error} onRetry={load} />;
  if (!data) return <Loading />;
  const set = (change: Partial<Draft>) => setD({ ...d, ...change });

  function look() {
    if (!data) return;
    const p = problem(d, data.title_max, data.body_max);
    setErr(p);
    if (!p) setPreview(true);
  }

  async function send() {
    if (busy) return;
    setBusy(true);
    setErr('');
    key.current ||= newKey();
    try {
      const sent = await announcementsApi.send({ ...d, send_key: key.current });
      key.current = '';
      setD(EMPTY);
      setPreview(false);
      setData((now) => now && { ...now, items: [sent, ...now.items.filter((i) => i.id !== sent.id)] });
      toast(`Sent to ${peopleWord(sent.people)}.`);
    } catch (x) {
      setErr(errorText(x, 'Could not send.'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5 pb-24">
      <PageTitle title="Announcements" sub="One message to all active staff, by bell and email." />
      {err && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">{err}</p>}

      {preview ? (
        <Card title="Check it before sending" sub="It can't be changed or taken back once it is sent.">
          <div className="rounded-xl border border-portal-line p-4">
            <h3 className="break-words text-lg font-bold text-portal-ink">{d.title.trim()}</h3>
            <p className="mt-2 whitespace-pre-wrap break-words text-sm text-portal-text">{d.body.trim()}</p>
          </div>
          <p className="mt-4 text-sm text-portal-text">
            This goes to <strong>{peopleWord(data.people)}</strong>, {d.email ? 'by bell and email' : 'by bell only'}.{' '}
            {d.kind === 'ack' ? 'They are asked to press "I have read this".' : 'Opening it counts as read.'}
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <Button variant="primary" onClick={send} disabled={busy || data.people === 0}>{busy ? 'Sending…' : `Send to ${peopleWord(data.people)}`}</Button>
            <Button onClick={() => setPreview(false)} disabled={busy}>Back to editing</Button>
          </div>
        </Card>
      ) : (
        <Card title="New announcement">
          <div className="space-y-4">
            <label className="block text-sm">Title
              <input className="input mt-1 w-full" value={d.title} maxLength={data.title_max} onChange={(e) => set({ title: e.target.value })} />
            </label>
            <label className="block text-sm">Message
              <textarea className="input mt-1 min-h-40 w-full" value={d.body} maxLength={data.body_max} onChange={(e) => set({ body: e.target.value })} />
              <span className="mt-1 block text-xs text-portal-muted">{d.body.length} of {data.body_max} characters</span>
            </label>
            <div className="text-sm">
              <p className="mb-1">What should people do?</p>
              <Segmented options={KINDS} value={d.kind} onChange={(kind) => set({ kind })} label="What should people do?" />
            </div>
            <div>
              <Switch label="Also send by email" showLabel checked={d.email} onChange={(email) => set({ email })} />
              <p className="mt-1 text-xs text-portal-muted">
                {data.email_works
                  ? 'The email has the title and a link. People who switched portal emails off get only the bell.'
                  : 'Emails are switched off on this server, so people will get only the bell.'}
              </p>
            </div>
            <Button variant="primary" onClick={look}>Preview</Button>
          </div>
        </Card>
      )}

      <PastAnnouncements data={data} setData={setData} />
    </div>
  );
}
