'use client';
// The attendance page's live clock in IST, as "hh:mm:ss am". Empty until the page has mounted (the server and
// the browser would disagree on the time). The page re-renders every second with it.
import { useEffect, useState } from 'react';

export function useLiveClock() {
  const [liveClock, setLiveClock] = useState('');

  // Live second-by-second clock in IST
  useEffect(() => {
    const updateClock = () => {
      const now = new Date();
      setLiveClock(
        now.toLocaleTimeString('en-US', {
          timeZone: 'Asia/Kolkata',
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
          hour12: true,
        }).toLowerCase()
      );
    };
    updateClock();
    const t = setInterval(updateClock, 1000);
    return () => clearInterval(t);
  }, []);

  return liveClock;
}
