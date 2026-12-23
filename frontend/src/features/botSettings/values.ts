import type { BotSettings } from './api';

/** A limit as typed: empty = the standard number (null); a whole number in range; anything else = undefined (refused). */
export function limitOf(text: string, max: number): number | null | undefined {
  const t = text.trim();
  if (!t) return null;
  const n = Number(t);
  return /^\d+$/.test(t) && n >= 1 && n <= max ? n : undefined;
}

/** Is the AI really answering, and if not, why. */
export function aiState(s: Pick<BotSettings, 'key_set' | 'open_to' | 'ai_on'>): { tone: 'ok' | 'warn'; text: string } {
  if (!s.key_set) return { tone: 'warn', text: 'Off: the server has no key (STAFF_BOT_KEY)' };
  if (s.open_to === 'off') return { tone: 'warn', text: 'Off in the server settings (modules.ini, bot_ai)' };
  if (!s.ai_on) return { tone: 'warn', text: 'Paused' };
  return { tone: 'ok', text: s.open_to === 'admin' ? 'On, for admins only' : 'On, for all staff' };
}
