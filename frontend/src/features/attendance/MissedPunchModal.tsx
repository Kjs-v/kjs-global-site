'use client';
// Missed a Punch?: the attendance page's regularization form (moved from the page as is).
import { todayIST } from '@/shared/ui/ui';
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import FormModal from './FormModal';
import { useRef } from 'react';
import { useFormDraft } from '@/shared/lib/useFormDraft';
import DraftNote from '@/shared/ui/DraftNote';
import type { PageMsg } from './LeaveModal';

export default function MissedPunchModal({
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
  const draft = useFormDraft('missed-punch', formEl);
  const cancel = () => { draft.clear(); onClose(); };

  async function handleRegularize(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setMsg(null);
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
    try {
      await api('/attendance/regularizations', {
        method: 'POST',
        body: { day: f.day, check_in: f.check_in, check_out: f.check_out || null, reason: f.reason },
      });
      setMsg({ ok: true, text: 'Missed punch request submitted!' });
      draft.clear();
      onClose();
      onSaved();
    } catch (err) {
      setMsg({ ok: false, text: errorText(err, 'Could not send request.') });
    }
  }

  return (
    <FormModal title="Missed a Punch?" submitLabel="Send Fix Request" onClose={cancel} onSubmit={handleRegularize} formRef={formEl}>
      <DraftNote draft={draft} />
      <div>
        <label className="label">Day</label>
        <input type="date" name="day" required max={todayIST()} className="input" />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="label">Check In Time</label>
          <input type="time" name="check_in" required className="input" />
        </div>
        <div>
          <label className="label">Check Out Time (Optional)</label>
          <input type="time" name="check_out" className="input" />
        </div>
      </div>
      <div>
        <label className="label">Reason</label>
        <input
          name="reason"
          required
          minLength={3}
          maxLength={500}
          className="input"
          placeholder="Forgot to punch, had client meeting..."
        />
      </div>
    </FormModal>
  );
}
