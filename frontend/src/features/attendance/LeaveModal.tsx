'use client';
// Apply Leave, and Change dates of a request (`change`): the attendance page's leave form. Too few days never stop it:
// the form says so, HR decides about the rest.
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { useMe } from '@/shared/lib/me';
import { canSee } from '@/shared/lib/modules';
import FormModal from './FormModal';
import { addDocuments } from './LeaveDocuments';
import type { LeaveCheck, LeaveRequest, LeaveTypeOption } from './api';
import { checkText, leaveBody } from './leave';
import { useEffect, useRef, useState } from 'react';
import { useFormDraft } from '@/shared/lib/useFormDraft';
import DraftNote from '@/shared/ui/DraftNote';

export type PageMsg = { ok: boolean; text: string } | null;

export default function LeaveModal({ setMsg, onClose, onSaved, change }: {
  setMsg: (msg: PageMsg) => void;
  onClose: () => void;
  onSaved: () => void;
  change?: LeaveRequest; // new dates for this request
}) {
  const me = useMe();
  const [types, setTypes] = useState<LeaveTypeOption[] | null>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  // What was typed is kept for draft_hours. Sent or cancelled: gone. Ready once the types are there to pick from.
  const formEl = useRef<HTMLFormElement>(null);
  const draft = useFormDraft(change ? `leave-change-${change.id}` : 'leave-request', formEl, { ready: types !== null });
  const [half, setHalf] = useState(change?.is_half_day ?? false);
  const [code, setCode] = useState(change?.leave_type ?? '');
  const [check, setCheck] = useState<LeaveCheck | null>(null);
  const checked = useRef(0); // only the newest answer counts
  const cancel = () => { draft.clear(); onClose(); };
  const type = types?.find((t) => t.code === code);

  useEffect(() => {
    api<LeaveTypeOption[]>('/attendance/leave-types')
      .then((t) => { setTypes(t); setCode((c) => c || t[0]?.code || ''); })
      .catch((e) => setErr(errorText(e, 'Could not load the leave types.')));
  }, []);

  // The balance line under the dates (only where balances show). The form's own fields are the truth: it is a draft form
  function look() {
    const mine = ++checked.current;
    if (!formEl.current || !canSee(me, 'leave')) return;
    const b = leaveBody(Object.fromEntries(new FormData(formEl.current)) as Record<string, string>);
    if (!b.leave_type || !b.start_date || !b.end_date || b.end_date < b.start_date) return setCheck(null);
    const q = new URLSearchParams({ leave_type: b.leave_type, start_date: b.start_date, end_date: b.end_date, half: String(b.is_half_day) });
    if (change) q.set('replaces', String(change.id));
    api<LeaveCheck>(`/leave/check?${q}`)
      .then((c) => { if (mine === checked.current) setCheck(c); })
      .catch(() => { if (mine === checked.current) setCheck(null); }); // only a hint: sending says what is wrong
  }

  async function send(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return; // a double click sends once
    setErr('');
    setBusy(true);
    const form = e.currentTarget;
    const files = Array.from(form.querySelector<HTMLInputElement>('input[type=file]')?.files ?? []);
    try {
      const path = change ? `/attendance/leaves/${change.id}/change` : '/attendance/leaves';
      const saved = await api<LeaveRequest>(path, { method: 'POST', body: leaveBody(Object.fromEntries(new FormData(form)) as Record<string, string>) });
      const failed = await addDocuments(saved.id, files);
      setMsg(failed.length
        ? { ok: false, text: `Your request was sent, but not every document: ${failed.join(' ')} Add it from the list.` }
        : { ok: true, text: change?.status === 'approved' ? 'New dates sent. Your leave stays as it is until they are approved.' : 'Leave request sent.' });
      draft.clear();
      onClose();
      onSaved();
    } catch (x) {
      setErr(errorText(x, 'Could not send it.'));
      setBusy(false);
    }
  }

  const said = checkText(check);
  return (
    <FormModal title={change ? 'Change dates' : 'Apply for Leave'} submitLabel={busy ? 'Sending…' : 'Send'} onClose={cancel} onSubmit={send} formRef={formEl}>
      <DraftNote draft={draft} />
      {change?.status === 'approved' && <p className="text-xs text-slate-500">Your approved leave stays as it is until your manager and HR approve the new dates.</p>}
      <div className="space-y-4" onChange={() => window.setTimeout(look, 0)}>
        <div>
          <label className="label" htmlFor="leave_type">Leave Type</label>
          <select id="leave_type" name="leave_type" required className="input" value={code} onChange={(e) => setCode(e.target.value)}>
            {!types && <option value={code}>Loading…</option>}
            {types?.map((t) => <option key={t.code} value={t.code}>{t.name}</option>)}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label" htmlFor="start_date">{half ? 'Date' : 'Start Date'}</label>
            <input id="start_date" type="date" name="start_date" required defaultValue={change?.start_date} className="input" />
          </div>
          {/* Both stay on the page, one hidden: a draft fills every field at once */}
          <div className={half ? 'hidden' : ''}>
            <label className="label" htmlFor="end_date">End Date</label>
            <input id="end_date" type="date" name="end_date" required={!half} defaultValue={change?.end_date} className="input" />
          </div>
          <div className={half ? '' : 'hidden'}>
            <label className="label" htmlFor="half_day_session">Which half</label>
            <select id="half_day_session" name="half_day_session" required={half} defaultValue={change?.half_day_session ?? ''} className="input">
              <option value="">Choose…</option>
              <option value="first_half">First half</option>
              <option value="second_half">Second half</option>
            </select>
          </div>
        </div>
        {(half || type?.half_day !== false) && (
          <label className="flex items-center gap-2 text-slate-700">
            <input type="checkbox" name="is_half_day" checked={half} onChange={(e) => setHalf(e.target.checked)} className="h-4 w-4 rounded border-slate-300" />
            Half Day Leave
          </label>
        )}
        {said && <p role="status" className={`text-xs ${check?.short ? 'text-amber-700' : 'text-emerald-700'}`}>{said}</p>}
      </div>
      <div>
        <label className="label" htmlFor="leave_reason">Reason</label>
        <textarea id="leave_reason" name="reason" required rows={3} minLength={3} maxLength={500} defaultValue={change?.reason} className="input" placeholder="Reason for leave application..." />
      </div>
      <div>
        <label className="label" htmlFor="leave_files">{type?.needs_document ? 'Document (this type needs one)' : 'Document (if you have one)'}</label>
        <input id="leave_files" type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.webp" className="block w-full text-xs" />
        <p className="mt-1 text-xs text-slate-500">Only you, your manager and HR can open it. You can add it later too.</p>
      </div>
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
    </FormModal>
  );
}
