// KJS Bot buttons (B2): which API decides each kind of request. The same calls the Approvals page makes, so the
// server checks the same permissions. Backend: bot_service.ACTIONS.
export type BotAction = { type: 'leave' | 'punch' | 'file'; id: number; step?: 'manager' | 'hr' }; // step: leave only

export function decisionCall(a: BotAction): string {
  if (a.type === 'leave') return `/attendance/leaves/approvals/${a.id}`;
  if (a.type === 'punch') return `/attendance/approvals/${a.id}`;
  return `/files/${a.id}/delete-decision`;
}

/** What the button sends. Leave names the step it was shown for, and a rejection says why. */
export function decisionBody(a: BotAction, approve: boolean, reason = ''): Record<string, unknown> {
  return a.type === 'leave' ? { approve, step: a.step, ...(approve ? {} : { rejection_reason: reason }) } : { approve };
}

/** The question before rejecting a leave request; null = nothing to ask. */
export const reasonQuestion = (a: BotAction, approve: boolean): string | null =>
  a.type === 'leave' && !approve ? 'Why are you rejecting it? The employee sees this.' : null;

/** Approving a file delete removes the file for good: ask first, as the Approvals page does. Nothing else asks. */
export function confirmText(a: BotAction, approve: boolean): string | null {
  return approve && a.type === 'file' ? 'Delete this file for good?' : null;
}

const ANSWER_WAIT_MS = 60_000; // the server answers or gives up well before (bot.ini ai_timeout_seconds)

/** The small line above the message box while KJS Bot has its AI: "typing" while my question waits for its answer,
 *  else the notice that what is typed goes to an outside AI company. */
export function botLine(last: { sender_id: number | null; created_at: string } | undefined, meId: number, now = Date.now()): string {
  if (last?.sender_id === meId && now - new Date(last.created_at).getTime() < ANSWER_WAIT_MS) return 'KJS Bot is typing…';
  return 'Uses AI (Groq). Don\u2019t type passwords or customer details.';
}
