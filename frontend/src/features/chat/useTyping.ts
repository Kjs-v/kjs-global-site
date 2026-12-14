'use client';
// KJS Chat: who is typing where (live `typing` events). Each signal shows for `showSeconds`
// (config/chat.ini typing_show_seconds); the person's message arriving clears it at once.
import { useCallback, useEffect, useState } from 'react';
import { pruneTyping, type TypingMap } from './people';

export function useTyping(showSeconds: number) {
  const [map, setMap] = useState<TypingMap>({});

  const heard = useCallback((channelId: number, userId: number) => {
    setMap((m) => ({ ...m, [channelId]: { ...m[channelId], [userId]: Date.now() + showSeconds * 1000 } }));
  }, [showSeconds]);

  const stopped = useCallback((channelId: number, userId: number) => {
    setMap((m) => (m[channelId]?.[userId] ? pruneTyping({ ...m, [channelId]: { ...m[channelId], [userId]: 0 } }, Date.now()) : m));
  }, []);

  // While anyone is typing: tidy up once a second, so "typing…" goes away when the time is up
  const anyone = Object.keys(map).length > 0;
  useEffect(() => {
    if (!anyone) return;
    const t = setInterval(() => setMap((m) => pruneTyping(m, Date.now())), 1000);
    return () => clearInterval(t);
  }, [anyone]);

  return { map, heard, stopped };
}
