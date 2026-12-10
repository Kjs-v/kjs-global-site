'use client';
// How long the break has run ("5:07"), ticking every second. Only this small piece redraws each tick.
import { useNow } from '@/shared/lib/now';
import { breakClock } from './breaks';

export function BreakTimer({ since }: { since: string }) {
  return <>{breakClock(since, useNow())}</>;
}
