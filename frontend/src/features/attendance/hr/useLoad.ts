'use client';
// Loads one API answer: { data, err, load }. Only the newest answer counts.
import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '@/shared/lib/api';

export function useLoad<T>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const latest = useRef(0);
  const load = useCallback(() => {
    const mine = ++latest.current;
    api<T>(path)
      .then((d) => { if (mine === latest.current) { setData(d); setErr(null); } })
      .catch((e) => { if (mine === latest.current) setErr(e); });
  }, [path]);
  useEffect(() => { load(); }, [load]);
  return { data, err, load };
}
