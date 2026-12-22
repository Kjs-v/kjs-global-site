'use client';
// Apply Leave: the attendance page's leave form (moved from the page as is).
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import FormModal from './FormModal';
import { leaveBody } from './leave';
import { useRef, useState } from 'react';
import { useFormDraft } from '@/shared/lib/useFormDraft';
import DraftNote from '@/shared/ui/DraftNote';

export type PageMsg = { ok: boolean; text: string } | null;

export default function LeaveModal({
  setMsg,
  onClose,
  onSaved,
}: {
  setMsg: (msg: PageMsg) => void;
  onClose: () => void;
  onSaved: () => void;
}) {
  // What was typed is kept for draft_hours. Sent or cancelled: gone.
  const formEl = useRef<HTMLFormElement>(null);
  const draft = useFormDraft('leave-request', formEl);
  const [half, setHalf] = useState(false);
  const cancel = () => { draft.clear(); onClose(); };

  async function handleApplyLeave(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setMsg(null);
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
    try {
      await api('/attendance/leaves', {
        method: 'POST',
        body: leaveBody(f),
      });
      setMsg({ ok: true, text: 'Leave application submitted!' });
      draft.clear();
      onClose();
      onSaved();
    } catch (err) {
      setMsg({ ok: false, text: errorText(err, 'Could not submit leave.') });
    }
  }

  return (
    <FormModal title="Apply for Leave" submitLabel="Submit Application" onClose={cancel} onSubmit={handleApplyLeave} formRef={formEl}>
      <DraftNote draft={draft} />
      <div>
        <label className="label">Leave Type</label>
        <select name="leave_type" required className="input">
          <option value="casual">Casual Leave</option>
          <option value="sick">Sick Leave</option>
          <option value="earned">Earned Leave</option>
          <option value="unpaid">Unpaid Leave</option>
        </select>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="label">{half ? 'Date' : 'Start Date'}</label>
          <input type="date" name="start_date" required className="input" />
        </div>
        {/* Both stay on the page, one hidden: a draft fills every field at once */}
        <div className={half ? 'hidden' : ''}>
          <label className="label">End Date</label>
          <input type="date" name="end_date" required={!half} className="input" />
        </div>
        <div className={half ? '' : 'hidden'}>
          <label className="label" htmlFor="half_day_session">Which half</label>
          <select id="half_day_session" name="half_day_session" required={half} defaultValue="" className="input">
            <option value="">Choose…</option>
            <option value="first_half">First half</option>
            <option value="second_half">Second half</option>
          </select>
        </div>
      </div>
      <label className="flex items-center gap-2 text-slate-700">
        <input type="checkbox" name="is_half_day" checked={half} onChange={(e) => setHalf(e.target.checked)} className="h-4 w-4 rounded border-slate-300" />
        Half Day Leave
      </label>
      <div>
        <label className="label">Reason</label>
        <textarea
          name="reason"
          required
          rows={3}
          minLength={3}
          maxLength={500}
          className="input"
          placeholder="Reason for leave application..."
        />
      </div>
    </FormModal>
  );
}
