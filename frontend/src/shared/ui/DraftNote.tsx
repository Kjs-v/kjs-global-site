'use client';
// "Draft restored · Discard": shown at the top of a form that was filled in from a draft (shared/lib/useDraft), so
// nobody takes it for fresh data. Discard throws the draft away and empties the form.
import type { Draft } from '@/shared/lib/useDraft';

export default function DraftNote({ draft, className = '' }: { draft: Draft; className?: string }) {
  if (!draft.restored) return null;
  return (
    <p role="status" className={`flex items-center gap-2 rounded-md bg-amber-50 px-3 py-1.5 text-xs text-amber-900 ${className}`}>
      <span>
        Draft restored: what you typed last time is filled in.
        {draft.changed && ' This was changed by someone else since your draft: only the fields you changed were put back.'}
      </span>
      <button type="button" onClick={draft.discard} className="font-semibold underline hover:no-underline">
        Discard
      </button>
    </p>
  );
}
