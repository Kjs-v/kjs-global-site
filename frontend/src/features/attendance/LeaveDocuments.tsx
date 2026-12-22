'use client';
// Documents of a leave request: the employee adds and removes them, whoever decides can open them (the server checks).
import { useRef, useState } from 'react';
import { api, upload } from '@/shared/lib/api';
import FileList from '@/shared/ui/FileList';
import { errorText } from '@/shared/ui/LoadError';
import { Button } from '@/shared/ui/ui';
import type { LeaveRequest } from './api';

/** Adds the picked files to a request. Returns what went wrong, one line per file (empty = all saved). */
export async function addDocuments(leaveId: number, files: File[]): Promise<string[]> {
  const failed: string[] = [];
  for (const file of files) { // one by one: they are numbered in order
    const form = new FormData();
    form.set('file', file);
    try {
      await upload(`/attendance/leaves/${leaveId}/documents`, form);
    } catch (e) {
      failed.push(`${file.name}: ${errorText(e, 'Upload failed.')}`);
    }
  }
  return failed;
}

/** `mine`: my own request, so I may add and remove. */
export default function LeaveDocuments({ leave, mine = false, onChanged }: { leave: LeaveRequest; mine?: boolean; onChanged?: () => void }) {
  const [open, setOpen] = useState(false);
  const [version, setVersion] = useState(0); // draws the list again after a change
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const input = useRef<HTMLInputElement>(null);
  const canAdd = mine && ['pending', 'approved'].includes(leave.status);
  if (!leave.documents && !canAdd) return leave.needs_document ? <p className="text-xs text-amber-700">No document was added.</p> : null;

  async function add(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    if (!files.length) return;
    setBusy(true);
    setErr((await addDocuments(leave.id, files)).join(' '));
    setBusy(false);
    setVersion((v) => v + 1);
    setOpen(true);
    if (input.current) input.current.value = '';
    onChanged?.();
  }
  async function remove(id: number) {
    setErr('');
    try {
      await api(`/attendance/leaves/${leave.id}/documents/${id}`, { method: 'DELETE' });
      setVersion((v) => v + 1);
      onChanged?.();
    } catch (e) {
      setErr(errorText(e, 'Could not remove it.'));
    }
  }
  return (
    <div className="space-y-2 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        {leave.documents > 0 && <Button size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide documents' : `Documents (${leave.documents})`}</Button>}
        {canAdd && (
          <label className={`btn-ghost cursor-pointer py-1 text-xs ${busy ? 'opacity-50' : ''}`}>
            {busy ? 'Uploading…' : 'Add a document'}
            <input ref={input} type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.webp" className="hidden" disabled={busy} onChange={add} />
          </label>
        )}
        {leave.needs_document && !leave.documents && <span className="text-amber-700">This type needs a document.</span>}
      </div>
      {err && <p role="alert" className="text-red-700">{err}</p>}
      {open && leave.documents > 0 && (
        <FileList key={version} ownerType="leave" ownerId={String(leave.id)} canUpload={false} canRequestDelete={false}
          onRemove={mine && leave.status === 'pending' ? (f) => void remove(f.id) : undefined} />
      )}
    </div>
  );
}
