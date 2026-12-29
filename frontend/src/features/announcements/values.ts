// Announcements: what the page says in words, and the check before the preview.
import type { Draft, Sent } from './api';

/** Why it can't be sent yet, or '' when it can. */
export function problem(d: Pick<Draft, 'title' | 'body'>, titleMax: number, bodyMax: number): string {
  const title = d.title.trim(), body = d.body.trim();
  if (!title) return 'Please write a title.';
  if (!body) return 'Please write the message.';
  if (title.length > titleMax) return `Keep the title to ${titleMax} characters or fewer.`;
  if (body.length > bodyMax) return `Keep the message to ${bodyMax} characters or fewer.`;
  return '';
}

export const peopleWord = (n: number) => (n === 1 ? '1 person' : `${n} people`);

/** "Read by 30 of 42", or for one that asks for the button "Confirmed by 12 of 42 (30 opened it)". */
export function progress(s: Pick<Sent, 'kind' | 'people' | 'read' | 'acked'>): string {
  return s.kind === 'ack' ? `Confirmed by ${s.acked} of ${s.people} (${s.read} opened it)` : `Read by ${s.read} of ${s.people}`;
}
