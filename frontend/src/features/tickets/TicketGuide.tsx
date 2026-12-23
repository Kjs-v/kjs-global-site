'use client';
// "Show me" on the New ticket form: fills the fields one by one, then stops. It never presses Raise ticket, and never
// writes over something the person typed (the form's `fill` says no to those).
import { useEffect, useRef, useState } from 'react';
import type { GuideField, GuideStep } from './guideSteps';

const LOOK_MS = 700; // the field is marked first, then filled
const STEP_MS = 2600; // long enough to read the note

export default function TicketGuide({ steps, word, fill, onAt }: {
  steps: GuideStep[]; word: (x: string) => string;
  fill: (step: GuideStep) => boolean; // false: left alone
  onAt: (field: GuideField | null) => void; // the field being shown now; null: finished or stopped
}) {
  const [at, setAt] = useState(0);
  const [stopped, setStopped] = useState(false);
  const [left, setLeft] = useState<string[]>([]); // fields it could not fill
  const calls = useRef({ fill, onAt });
  useEffect(() => { calls.current = { fill, onAt }; });
  const step = stopped ? undefined : steps[at];

  useEffect(() => {
    calls.current.onAt(step?.field ?? null);
    if (!step) return;
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    document.getElementById(`nt-${step.field}`)?.scrollIntoView({ block: 'center', behavior: calm ? 'auto' : 'smooth' });
    const put = setTimeout(() => {
      if (step.value === null) setLeft((l) => (l.includes(step.label) ? l : [...l, step.label]));
      else calls.current.fill(step);
    }, LOOK_MS);
    const next = setTimeout(() => setAt((n) => n + 1), STEP_MS);
    return () => { clearTimeout(put); clearTimeout(next); };
  }, [step]);

  return (
    <div className="sticky top-0 z-10 flex items-center gap-3 border-b border-amber-200 bg-amber-50 px-5 py-2 text-sm text-amber-900">
      <p role="status" className="min-w-0 flex-1">
        {step ? <><b>{at + 1} of {steps.length} · {word(step.label)}:</b> {step.note}</>
          : stopped ? 'Stopped. Fill in the rest yourself.'
            : <>Done. Check it, then press <b>{word('Raise ticket')}</b>. Nothing is saved before that.</>}
        {!step && left.length > 0 && ` Please pick yourself: ${left.map(word).join(', ')}.`}
      </p>
      {step && <button type="button" onClick={() => setStopped(true)} className="shrink-0 font-semibold underline hover:no-underline">Stop</button>}
    </div>
  );
}
