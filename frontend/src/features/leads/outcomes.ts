'use client';
// The one outcome list (plan C), from the server (GET /employee/outcomes): leads and imported records use the same
// words. Read once per page load; until it arrives (or if it fails) the built-in copy below is used.
import { useEffect, useState } from 'react';
import { api } from '@/shared/lib/api';

export type Outcome = { key: string; label: string; kind: 'worked' | 'waste' };

export const DEFAULT_OUTCOMES: Outcome[] = [
  { key: 'quote_sent', label: 'Quote sent', kind: 'worked' },
  { key: 'sample_sent', label: 'Sample sent', kind: 'worked' },
  { key: 'order_won', label: 'Order won', kind: 'worked' },
  { key: 'call_back', label: 'Call back', kind: 'worked' },
  { key: 'no_reply', label: 'No reply', kind: 'worked' },
  { key: 'not_interested', label: 'Not interested', kind: 'waste' },
  { key: 'wrong_number', label: 'Wrong number', kind: 'waste' },
  { key: 'duplicate', label: 'Duplicate', kind: 'waste' },
  { key: 'spam', label: 'Spam', kind: 'waste' },
];

let cached: Promise<Outcome[]> | null = null;

/** The outcome list; the built-in copy until the server's arrives. */
export function useOutcomes(): Outcome[] {
  const [list, setList] = useState<Outcome[]>(DEFAULT_OUTCOMES);
  useEffect(() => {
    cached ??= api<Outcome[]>('/employee/outcomes').catch(() => { cached = null; return DEFAULT_OUTCOMES; });
    let live = true;
    cached.then((l) => { if (live && Array.isArray(l) && l.length) setList(l); });
    return () => { live = false; };
  }, []);
  return list;
}
