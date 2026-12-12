'use client';
// Settings: every tunable value, where it comes from (env var / ini file / built-in default)
// and which file to edit. Secrets are never shown (they live only in .env).
import { useCallback, useEffect, useState } from 'react';
import { useToast } from '@/shared/ui/Toast';
import { Button, buttonClass, Chip, PageTitle } from '@/shared/ui/ui';
import { words } from '@/shared/lib/plain-words';
import { api, ApiFailure } from '@/shared/lib/api';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import Link from 'next/link';
import { useMe } from '@/shared/lib/me';
import { can } from '@/shared/lib/can';
import { canSee } from '@/shared/lib/modules';

type Row = { key: string; value: unknown; default: unknown; source: 'env' | 'portal' | 'ini' | 'default'; file: string; env_var: string };

const show = (v: unknown) => (Array.isArray(v) ? v.join(', ') : typeof v === 'object' && v ? Object.entries(v).map(([k, x]) => `${k}=${x}`).join(', ') || '—' : String(v));
// Where a value comes from, in words. A server setting (env var) beats the file; the code name is in the tooltip.
// portal: changed in Settings > Background jobs (beats the file, not a server setting)
const SOURCE = { env: { tone: 'warn', label: 'Server setting' }, portal: { tone: 'warn', label: 'Changed in the portal' }, ini: { tone: 'ok', label: 'From the file' }, default: { tone: 'plain', label: 'Default' } } as const;

export default function SettingsPage() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [filter, setFilter] = useState('');
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const toast = useToast();
  const me = useMe();
  const load = useCallback(() => {
    setLoadErr(null);
    api<Row[]>('/admin/config').then(setRows).catch(setLoadErr);
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  async function reload() {
    try {
      setRows(await api<Row[]>('/admin/config/reload', { method: 'POST', safeToRepeat: true }));
    } catch (e) {
      toast(e instanceof ApiFailure ? e.message : 'Could not reload. Please try again.', 'error');
    }
  }

  if (loadErr) return <LoadError error={loadErr} onRetry={load} />;
  if (!rows) return <Loading />;
  // Search matches the code name and the plain words ("respond minutes" finds sla.respond_minutes)
  const q = filter.trim().toLowerCase();
  const shown = rows.filter((r) => r.key.includes(q) || words(r.key.replace(/\./g, ' ')).includes(q));
  const groups = Array.from(new Set(shown.map((r) => r.key.split('.')[0])));

  return (
    <div className="space-y-6">
      <PageTitle title="Manage settings" sub="To change a value, edit the file shown (on the server) and save. It applies within a few seconds, no restart.">
        <div className="flex flex-wrap gap-2">
          <label className="sr-only" htmlFor="settings-search">Search settings</label>
          <input id="settings-search" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Search, e.g. respond" className="input w-48" />
          <Button onClick={reload}>Re-read files now</Button>
          {can(me, 'roles.manage') && canSee(me, 'roles') && <Link href="/admin/settings/roles" className={buttonClass('outline')}>Roles</Link>}
        </div>
      </PageTitle>
      {groups.map((g) => (
        <section key={g} className="space-y-2">
          <h2 className="text-base font-bold text-portal-ink">{words(g, true)} <span className="text-xs font-normal text-portal-muted">config/{g}.ini</span></h2>
          <div className="card overflow-x-auto">
            <table className="w-full text-sm text-portal-text">
              <tbody className="divide-y divide-portal-line-soft">
                {shown.filter((r) => r.key.startsWith(`${g}.`)).map((r) => (
                  <tr key={r.key}>
                    {/* The name in words; the exact key (to type in the file) small underneath */}
                    <td className="w-1/3 px-4 py-2.5">
                      <p className="font-medium text-portal-ink">{words(r.key.split('.').slice(1).join(' '), true)}</p>
                      <p className="font-mono text-[11px] text-portal-muted">{r.key.split('.').slice(1).join('.')}{r.source === 'env' ? ` · ${r.env_var}` : ''}</p>
                    </td>
                    <td className="break-words px-4 py-2.5 font-semibold text-portal-ink">{show(r.value)}</td>
                    <td className="px-4 py-2.5"><Chip tone={(SOURCE[r.source] ?? SOURCE.ini).tone}>{(SOURCE[r.source] ?? SOURCE.ini).label}</Chip></td>
                    <td className="px-4 py-2.5 text-xs text-portal-muted">{r.source !== 'default' && show(r.value) !== show(r.default) ? `Default: ${show(r.default)}` : ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </div>
  );
}
