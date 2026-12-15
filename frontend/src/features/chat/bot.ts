// KJS Bot buttons (B2): which API decides each kind of request. The same calls the Approvals page makes, so the
// server checks the same permissions. Backend: bot_service.ACTIONS.
export type BotAction = { type: 'leave' | 'punch' | 'file'; id: number };

export function decisionCall(a: BotAction): string {
  if (a.type === 'leave') return `/attendance/leaves/approvals/${a.id}`;
  if (a.type === 'punch') return `/attendance/approvals/${a.id}`;
  return `/files/${a.id}/delete-decision`;
}

/** Approving a file delete removes the file for good: ask first, as the Approvals page does. Nothing else asks. */
export function confirmText(a: BotAction, approve: boolean): string | null {
  return approve && a.type === 'file' ? 'Delete this file for good?' : null;
}

