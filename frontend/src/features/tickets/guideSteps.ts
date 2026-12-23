// The steps of "Show me" for the New ticket form: what KJS Bot prepared, one field at a time, with a short note each.
import type { Colleague } from '@/shared/lib/api';
import type { TicketSettings } from './tickets';

export type GuideField = 'title' | 'description' | 'severity' | 'kind' | 'project' | 'assignee';
/** value null: this one can't be filled in (the list changed, the person left): the person picks it. */
export type GuideStep = { field: GuideField; label: string; note: string; value: string | number | null };

const text = (v: unknown) => (typeof v === 'string' ? v : '');

export function ticketSteps(v: Record<string, unknown>, settings: TicketSettings, people: Colleague[]): GuideStep[] {
  const listed = (key: unknown, list: { key: string }[]) => (list.some((x) => x.key === key) ? text(key) : null);
  const steps: GuideStep[] = [
    { field: 'title', label: 'Title', note: 'say in a few words what it is about.', value: text(v.title) || null },
    { field: 'description', label: 'Description', note: 'what happened, where and since when.', value: text(v.description) || null },
    { field: 'severity', label: 'Severity', note: 'how urgent it is. It sets the time limits.', value: listed(v.severity, settings.severities) },
    { field: 'kind', label: 'Type', note: 'what sort of work it is.', value: listed(v.kind, settings.types) },
    { field: 'project', label: 'Project', note: 'where it belongs.', value: listed(v.project, settings.projects) },
  ];
  const who = v.assignee_id;
  if (typeof who === 'number')
    steps.push({ field: 'assignee', label: 'Assignee', note: 'who should do it. Leave it empty if you are not sure.', value: people.some((p) => p.id === who) ? who : null });
  return steps;
}
