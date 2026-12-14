// KJS Chat: small helpers for people in the chat (no React, so they are unit-tested in tests/notices.test.mjs).
// Status dots: online = the chat page is open, break = on a break today, offline = neither
// (backend/app/services/chat_sidebar.py decides; this only shows it).
export type Presence = 'online' | 'break' | 'offline';

export const PRESENCE_LABEL: Record<Presence, string> = { online: 'Online', break: 'On a break', offline: 'Offline' };
export const PRESENCE_DOT: Record<Presence, string> = { online: 'bg-emerald-500', break: 'bg-amber-400', offline: 'bg-slate-300' };

/** "Vineet Pandey" -> "VP", "asha" -> "AS", "TECHNICAL TEAM" -> "TT". Never empty. */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return '?';
  if (words.length === 1) return [...words[0]].slice(0, 2).join('').toUpperCase();
  return ([...words[0]][0] + [...words[words.length - 1]][0]).toUpperCase();
}

// Literal class names (Tailwind only keeps classes it finds written out in the code)
const COLOURS = ['bg-rose-500', 'bg-orange-500', 'bg-amber-600', 'bg-emerald-600', 'bg-teal-600', 'bg-sky-600', 'bg-indigo-500', 'bg-violet-500', 'bg-fuchsia-600'];
/** The same colour for the same person, everywhere and on every visit. */
export const avatarColour = (id: number) => COLOURS[Math.abs(id) % COLOURS.length];

/** Search: every word typed is somewhere in the text, case and accents ignored ("vin pan" finds "Vineet Pandey"). */
export function matches(query: string, text: string): boolean {
  const plain = (s: string) => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
  const hay = plain(text);
  return plain(query).split(/\s+/).filter(Boolean).every((w) => hay.includes(w));
}

/** When the last message came, for the chat list: "02:15 pm" today, "Yesterday", else "7 Dec" (IST). */
export function whenShort(iso: string, now: Date = new Date()): string {
  const day = (d: Date) => d.toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
  const at = new Date(iso);
  if (day(at) === day(now)) return at.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' });
  if (day(at) === day(new Date(now.getTime() - 86_400_000))) return 'Yesterday';
  return at.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' });
}
