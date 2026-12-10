'use client';
// The current time that keeps ticking: useNow() gives Date.now() again every `everyMs` (1 second by default).
// Use it for any clock on screen. Reading Date.now() while React draws breaks the react-hooks/purity rule and
// shows a time that only moves when something else redraws the page.
import { useEffect, useState } from 'react';

export function useNow(everyMs = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), everyMs);
    return () => clearInterval(t);
  }, [everyMs]);
  return now;
}
