'use client';
// Saves a file the API makes (an Excel) through the browser. Throws an Error whose message can be shown.
import { SAVE_TIMEOUT_MS } from '@/shared/lib/api';

const FAILED = 'Could not make the file. Try again.';

export async function saveFile(path: string, name: string): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, { headers: { 'x-requested-with': 'kjs' }, signal: AbortSignal.timeout(SAVE_TIMEOUT_MS) });
  } catch {
    throw new Error(FAILED);
  }
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.message ?? FAILED);
  const url = URL.createObjectURL(await res.blob().catch(() => { throw new Error(FAILED); }));
  const a = Object.assign(document.createElement('a'), { href: url, download: name });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
