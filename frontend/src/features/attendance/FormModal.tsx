'use client';
// The frame of the attendance page's two forms (Apply Leave, Missed Punch): backdrop, card, title with ✕,
// the form's own fields, then Cancel and the submit button.
import type { FormEvent, ReactNode, Ref } from 'react';

export default function FormModal({
  title,
  submitLabel,
  onClose,
  onSubmit,
  children,
  formRef,
}: {
  title: string;
  submitLabel: string;
  onClose: () => void;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  children: ReactNode;
  formRef?: Ref<HTMLFormElement>; // the form, for its draft (shared/lib/useFormDraft)
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="card w-full max-w-lg p-6 space-y-4 shadow-2xl">
        <div className="flex items-center justify-between border-b pb-2">
          <h3 className="text-lg font-bold text-slate-900">{title}</h3>
          <button onClick={() => onClose()} className="text-slate-400 hover:text-slate-600">✕</button>
        </div>
        <form ref={formRef} method="post" onSubmit={onSubmit} className="space-y-4 text-sm">
          {children}
          <div className="flex justify-end gap-2 pt-2 border-t">
            <button type="button" onClick={() => onClose()} className="btn-ghost py-1.5">Cancel</button>
            <button type="submit" className="btn-dark py-1.5">{submitLabel}</button>
          </div>
        </form>
      </div>
    </div>
  );
}
