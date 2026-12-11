'use client';
// Settings > Protected permissions (the super admin only, roles.manage): which permissions only the super admin or a
// trusted admin ("Give protected permissions") may give or take away. Protecting one takes it from nobody. Two are
// always protected. The server checks everything again; its message is shown as it is.
import { useCallback, useEffect, useState } from 'react';
import { api, ApiFailure } from '@/shared/lib/api';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { Card, Chip, Switch } from '@/shared/ui/ui';
import { useToast } from '@/shared/ui/Toast';

export type ProtectedRow = { key: string; label: string; protected: boolean; fixed: boolean };

export default function ProtectedAdmin() {
  const [rows, setRows] = useState<ProtectedRow[] | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const toast = useToast();
  const load = useCallback(() => {
    setErr(null);
    return api<ProtectedRow[]>('/admin/protected-permissions').then(setRows).catch(setErr);
  }, []);
  useEffect(() => { load(); }, [load]);
  if (err) return <LoadError error={err} onRetry={load} />;
  if (!rows) return <Loading />;
  const flip = (r: ProtectedRow, on: boolean) => {
    setBusy(r.key);
    api<ProtectedRow[]>(`/admin/protected-permissions/${r.key}`, { method: 'PUT', body: { protected: on } })
      .then((next) => { setRows(next); toast(on ? `"${r.label}" is now protected.` : `"${r.label}" is no longer protected.`); })
      .catch((e) => toast(e instanceof ApiFailure ? e.message : 'Could not save it.', 'error'))
      .finally(() => setBusy(null));
  };
  return (
    <Card sub="Protected: only you, or a trusted admin who has it, can give it or take it away. Protecting one takes it from nobody.">
      <div className="divide-y divide-portal-line-soft">
        {rows.filter((r) => r.key !== 'leads.view').map((r) => (
          <div key={r.key} className="flex items-center justify-between gap-3 py-2.5">
            <div className="min-w-0">
              <p className="text-sm font-medium text-portal-ink">{r.label}</p>
              <p className="font-mono text-[11px] text-portal-muted">{r.key}</p>
            </div>
            <div className="flex items-center gap-2">
              {r.fixed && <Chip tone="info">Always protected</Chip>}
              <Switch checked={r.protected} onChange={(on) => flip(r, on)} label={`${r.label} protected`}
                disabled={r.fixed || busy !== null} />
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}
