'use client';
// "Report a problem" in the portal header: a bug, issue or suggestion for the developers.
// The page it is sent from and the date and time are added by themselves (the time by the server).
// With tickets on it raises a ticket (the type, project, severity and people set in Settings > Ticket settings);
// the screenshot goes on the ticket's Files. With tickets off it is saved as a complaint, as before.
import { useEffect, useMemo, useRef, useState } from 'react';
import { useDraft } from '@/shared/lib/useDraft';
import DraftNote from '@/shared/ui/DraftNote';
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import Spinner from '@/shared/ui/Spinner';
import { uploadOne } from '@/shared/ui/FileList';
import { Icon } from '@/shared/ui/icons';
import { useToast } from '@/shared/ui/Toast';
import { useMe } from '@/shared/lib/me';

// Fallbacks only: the real word minimums come from config/complaints.ini via me.limits
const MIN_TITLE_DEFAULT = 3;
const MIN_DESCRIPTION_DEFAULT = 15;
const words = (s: string) => s.trim().split(/\s+/).filter(Boolean).length;

export default function ReportProblem() {
  const toast = useToast();
  const limits = useMe()?.limits;
  const MIN_TITLE = limits?.complaint_min_title_words ?? MIN_TITLE_DEFAULT;
  const MIN_DESCRIPTION = limits?.complaint_min_description_words ?? MIN_DESCRIPTION_DEFAULT;
  const ref = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState('bug');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [shot, setShot] = useState<File | null>(null);
  const [path, setPath] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  // Goes up each time the form opens. The <dialog> stays on the page, so without a new key the file picker
  // would still show the last file's name while `shot` is empty: it would look attached but not be sent.
  const [round, setRound] = useState(0);
  // What was typed is kept for draft_hours while the form is open (not the screenshot). Sent or closed: gone.
  const typedNow = useMemo(() => ({ kind, title, description }), [kind, title, description]);
  const draft = useDraft('report-problem', typedNow, (d) => { setKind(d.kind); setTitle(d.title); setDescription(d.description); }, { ready: open });
  const shut = () => { draft.clear(); setOpen(false); };

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);

  function start() {
    setPath(window.location.pathname); // the page they are on now, without ?search parts
    setKind('bug');
    setTitle('');
    setDescription('');
    setShot(null);
    setRound((r) => r + 1); // a fresh, empty file picker
    setErr('');
    setOpen(true);
  }

  const titleWords = words(title);
  const descWords = words(description);
  const ready = titleWords >= MIN_TITLE && descWords >= MIN_DESCRIPTION;

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (!ready || busy) return;
    setBusy(true);
    setErr('');
    let saved: { id: number; ticket?: boolean; label?: string } | null = null;
    try {
      saved = await api<{ id: number; ticket?: boolean; label?: string }>('/complaints', { method: 'POST', body: { kind, title, description, page_path: path.slice(0, 300) } });
      if (shot) await uploadOne(saved.ticket ? 'ticket' : 'complaint', String(saved.id), shot);
      toast(saved.ticket ? `Thanks! Your report is ticket ${saved.label} in Tasks & Track.` : 'Thanks! Your report was sent to the developers.');
      shut();
    } catch (x) {
      const why = errorText(x, 'Something went wrong.');
      if (saved) {
        // The report is saved; only the screenshot failed. Don't let them send it twice.
        toast(`Your report was sent, but the screenshot was not: ${why}`, 'error');
        shut();
      } else {
        setErr(why);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" onClick={start} aria-label="Report a problem" title="Report a problem"
        className="flex h-8 items-center gap-1 rounded px-2 text-xs text-slate-600 hover:bg-stone-100 newlook:h-9 newlook:rounded-[10px] newlook:border newlook:border-portal-line newlook:px-3 newlook:text-[13px] newlook:font-medium newlook:text-portal-text newlook:hover:bg-portal-bg">
        <Icon name="info" className="h-4 w-4" />
        <span className="hidden sm:inline">Report a problem</span>
      </button>
      <dialog
        ref={ref}
        aria-labelledby="report-title"
        onCancel={(e) => {
          e.preventDefault(); // Escape: stay open while sending
          if (!busy) shut();
        }}
        onClose={() => {
          if (busy) ref.current?.showModal(); // closed by force while sending: keep showing it
          else shut();
        }}
        className="w-[calc(100vw-2rem)] max-w-lg rounded-2xl p-0 shadow-2xl backdrop:bg-black/40"
      >
        <form method="post" onSubmit={send} className="space-y-3 p-6">
          <h2 id="report-title" className="text-lg font-bold">Report a problem</h2>
          <DraftNote draft={draft} />
          <p className="text-xs text-slate-500">From page <span className="font-mono">{path}</span>. The date and time are added automatically. It becomes a ticket every staff member can see: leave out private details.</p>

          <div>
            <label htmlFor="rp-kind" className="label">Type</label>
            <select id="rp-kind" className="input" value={kind} onChange={(e) => setKind(e.target.value)} disabled={busy}>
              <option value="bug">Bug (something is broken)</option>
              <option value="issue">Issue (something is hard or wrong)</option>
              <option value="suggestion">Suggestion (an idea)</option>
            </select>
          </div>

          <div>
            <label htmlFor="rp-title" className="label">Title (at least {MIN_TITLE} words)</label>
            <input id="rp-title" className="input" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} disabled={busy}
              placeholder="Import button does nothing" />
            <p className={`mt-1 text-xs ${titleWords >= MIN_TITLE ? 'text-emerald-700' : 'text-slate-500'}`}>{titleWords} / {MIN_TITLE} words</p>
          </div>

          <div>
            <label htmlFor="rp-desc" className="label">Description (at least {MIN_DESCRIPTION} words)</label>
            <textarea id="rp-desc" className="input min-h-28" value={description} maxLength={5000} onChange={(e) => setDescription(e.target.value)} disabled={busy}
              placeholder="What did you do, what did you expect, and what happened instead?" />
            <p className={`mt-1 text-xs ${descWords >= MIN_DESCRIPTION ? 'text-emerald-700' : 'text-slate-500'}`}>{descWords} / {MIN_DESCRIPTION} words</p>
          </div>

          <div>
            <label htmlFor="rp-shot" className="label">Screenshot (optional)</label>
            <input key={round} id="rp-shot" type="file" accept=".png,.jpg,.jpeg,.webp" disabled={busy}
              onChange={(e) => setShot(e.target.files?.[0] ?? null)} className="text-sm" />
          </div>

          {err && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-700">{err}</p>}
          <div className="flex justify-end gap-2 pt-1">
            <button type="button" onClick={() => setOpen(false)} disabled={busy} className="btn-ghost">Cancel</button>
            <button type="submit" disabled={!ready || busy} aria-busy={busy} className="btn-dark">
              {busy && <Spinner />}
              {busy ? 'Sending…' : 'Send'}
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}
