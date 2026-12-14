'use client';
// The "load with retry" block many staff pages had copied: GET `path` when the page opens (and again when `path`
// changes), keep the answer in `data` and a failure in `error` for <LoadError onRetry={load} />. `load()` again
// (Try again, after a save) clears the error first; old data stays on screen while it loads and if it fails.
// `initial`: what `data` is before the first answer (null when not given). setData: for a page that changes the
// data itself (a save that answers with the new list).
import { useCallback, useEffect, useState, type Dispatch, type SetStateAction } from 'react';
import { api } from './api';

type Loaded<D> = { data: D; setData: Dispatch<SetStateAction<D>>; error: unknown; load: () => void };

export function useLoad<T>(path: string): Loaded<T | null>;
export function useLoad<T>(path: string, initial: T): Loaded<T>;
export function useLoad<T>(path: string, initial: T | null = null): Loaded<T | null> {
  const [data, setData] = useState<T | null>(initial);
  const [error, setError] = useState<unknown>(null);
  const load = useCallback(() => {
    setError(null);
    api<T>(path).then(setData).catch(setError);
  }, [path]);
  useEffect(() => {
    load();
  }, [load]);
  return { data, setData, error, load };
}
