// Has this person no order board at all? Then the menu leaves My order boards out. The answer comes with the portal's
// 30-second check; the last one is remembered in this browser, so the link doesn't flash on every page load.
// Not known yet (or an older server): not "no", so the link shows.
import { useEffect } from 'react';
import { useUpdates } from '@/shared/lib/updates';

const KEY = 'kjs_no_boards'; // the account it was last true for: another account here never gets this one's answer

function remembered(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null; // storage blocked: nothing remembered
  }
}

export function useNoBoards(accountId: number): boolean {
  const u = useUpdates(accountId);
  const none = u ? u.has_boards === false : remembered() === String(accountId);
  useEffect(() => {
    if (!u) return;
    try {
      if (none) localStorage.setItem(KEY, String(accountId));
      else if (remembered() === String(accountId)) localStorage.removeItem(KEY);
    } catch {}
  }, [u, none, accountId]);
  return none;
}
