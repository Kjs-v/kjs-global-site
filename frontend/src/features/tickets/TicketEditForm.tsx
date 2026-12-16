'use client';
// The ticket panel's "Edit" form for the title and description (TicketPanel.tsx, Details tab). An edit left half
// done is kept as a draft for draft_hours (shared/lib/useDraft) and comes back the next time Edit is clicked.
// Saving still goes through the panel, which asks "Why?" first; `onSave` gets the draft's clear, to call once saved.
import { useState } from 'react';
import { useDraft } from '@/shared/lib/useDraft';
import DraftNote from '@/shared/ui/DraftNote';
import { Button } from '@/shared/ui/ui';
import type { TicketChange } from './tickets';

export default function TicketEditForm({ id, title, description, maxLength, w, onSave, onCancel }: {
  id: number; title: string; description: string; maxLength: number; w: (x: string) => string;
  onSave: (body: TicketChange, saved: () => void) => void; onCancel: () => void;
}) {
  const [v, setV] = useState({ title, description });
  const draft = useDraft(`ticket-edit-${id}`, v, setV);
  return (
    <form className="space-y-2" onSubmit={(e) => {
      e.preventDefault();
      const body: TicketChange = {};
      if (v.title !== title) body.title = v.title;
      if (v.description !== description) body.description = v.description;
      if (Object.keys(body).length) onSave(body, draft.clear);
      else { draft.clear(); onCancel(); }
    }}>
      <DraftNote draft={draft} />
      <label className="label" htmlFor="tp-title">{w('Title')}</label>
      <input id="tp-title" value={v.title} maxLength={200} onChange={(e) => setV({ ...v, title: e.target.value })} className="input" />
      <label className="label" htmlFor="tp-desc">{w('Description')}</label>
      <textarea id="tp-desc" rows={8} value={v.description} maxLength={maxLength} onChange={(e) => setV({ ...v, description: e.target.value })} className="input" />
      <div className="flex gap-2"><Button type="submit" variant="primary" size="sm">Save</Button><Button size="sm" onClick={() => { draft.clear(); onCancel(); }}>Cancel</Button></div>
    </form>
  );
}
