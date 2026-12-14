'use client';
// KJS Chat: who is online, on a break or offline (GET /chat/presence), kept fresh by live `presence` events
// and a re-check every refresh_seconds (config/chat.ini) for what isn't pushed (a break closed by check-out).
import { useCallback, useEffect, useState } from 'react';
import { api } from '@/shared/lib/api';
import type { Presence } from './people';

const FALLBACK_SECONDS = 60; // until the server says (config/chat.ini presence_refresh_seconds)
// "typing…": fallbacks until the server says (config/chat.ini typing_send_seconds, typing_show_seconds)
export type TypingTimes = { send: number; show: number };
const FALLBACK_TYPING: TypingTimes = { send: 3, show: 6 };

export function usePresence() {
  const [states, setStates] = useState<Record<number, Presence>>({});
  const [every, setEvery] = useState(FALLBACK_SECONDS);
  const [typing, setTyping] = useState<TypingTimes>(FALLBACK_TYPING);

  const load = useCallback(() => {
    api<{ states: Record<string, Presence>; refresh_seconds: number; typing_send_seconds?: number; typing_show_seconds?: number }>('/chat/presence')
      .then((d) => {
        setStates(Object.fromEntries(Object.entries(d.states).map(([id, s]) => [Number(id), s])));
        setEvery(d.refresh_seconds);
        if (d.typing_send_seconds && d.typing_show_seconds) setTyping({ send: d.typing_send_seconds, show: d.typing_show_seconds });
      })
      .catch(() => undefined); // dots are a nice-to-have: the chat works without them
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, every * 1000);
    return () => clearInterval(t);
  }, [load, every]);

  const set = useCallback((id: number, s: Presence) => setStates((all) => ({ ...all, [id]: s })), []);
  return { states, load, set, typing };
}
