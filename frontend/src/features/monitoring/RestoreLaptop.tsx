'use client';
// Take back the removal of a laptop. Nothing to install: it still has its own key and connects again by itself.
import { useState } from 'react';
import { useToast } from '@/shared/ui/Toast';
import { api, ApiFailure } from '@/shared/lib/api';
import { pokeUpdates } from '@/shared/lib/updates';

export default function RestoreLaptop({ laptop: x, reload }: { laptop: { id: number; name: string; hostname: string }; reload: () => void }) {
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const restore = () => {
    setBusy(true);
    api(`/monitoring/laptops/${x.id}/restore`, { method: 'POST' })
      .then(() => toast(`${x.hostname} is restored. It connects within about 10 minutes when it has internet`))
      .catch((e) => toast(e instanceof ApiFailure ? e.body.message : 'Could not save. Try again.', 'error'))
      .finally(() => { setBusy(false); setAsking(false); reload(); pokeUpdates(); }); // also after an error: it may be done already
  };
  if (!asking) return <button className="btn-ghost" onClick={() => setAsking(true)}>Restore</button>;
  return (
    <span className="flex min-w-72 flex-wrap items-center gap-2 text-slate-900">
      <span className="w-full">Monitoring of {x.name} starts again on this laptop, and it comes back unlocked. Nothing to install.</span>
      <button className="btn-dark" disabled={busy} onClick={restore}>{busy ? 'Restoring...' : 'Yes, restore'}</button>
      <button className="btn-ghost" disabled={busy} onClick={() => setAsking(false)}>Cancel</button>
    </span>
  );
}
