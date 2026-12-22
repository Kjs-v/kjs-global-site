// The steps of a leave request so far, one line each (my own list and the approver's).
import type { LeaveStep } from './api';
import { stepLine } from './leave';

export default function LeaveSteps({ steps }: { steps: LeaveStep[] }) {
  if (!steps.length) return null;
  return (
    <ul className="mt-2 space-y-0.5 text-xs text-slate-500">
      {steps.map((s, i) => <li key={i}>{stepLine(s)}{s.comment && s.decision !== 'skipped' ? `: “${s.comment}”` : ''}</li>)}
    </ul>
  );
}
