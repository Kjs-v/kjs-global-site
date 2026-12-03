'use client';
// Website: page text + SEO, the home page's numbers, partner logos, pop-up activity, partner applications. Changes show within a minute.
import { useCallback, useEffect, useState } from 'react';
import { useMe } from '@/shared/lib/me';
import { fmtIST, Msg, PageTitle, Pill } from '@/shared/ui/ui';
import { api, ApiFailure } from '@/shared/lib/api';
import { partnerLabel } from '@/features/partners/partners';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { useToast } from '@/shared/ui/Toast';
import HeroAdmin from '@/features/website-admin/HeroAdmin';
import { ActivityAdmin, PartnerLogosAdmin } from '@/features/website-admin/ShowcaseAdmin';

type TextRow = { key: string; label: string; value: string; changed: boolean };
type Partner = { id: number; name: string; company: string; partner_type: string; country: string; email: string; phone: string; message: string; status: string; created_at: string };

const countNew = (rows: Partner[]) => rows.filter((p) => p.status === 'new').length;

export default function WebsiteAdmin() {
  const me = useMe();
  const canEdit = me.permissions.includes('content.edit');
  const [tab, setTab] = useState<'texts' | 'hero' | 'logos' | 'activity' | 'partners'>(canEdit ? 'texts' : 'partners');
  const seesPartners = me.permissions.includes('leads.view_all');
  const tabs = [...(canEdit ? (['texts', 'hero', 'logos', 'activity'] as const) : []), ...(seesPartners ? (['partners'] as const) : [])];
  // How many partner applications wait for approve / reject: shown on the Partners tab.
  // Asked once here; the Partners list updates it each time it loads.
  const [newPartners, setNewPartners] = useState(0);
  useEffect(() => {
    if (!seesPartners) return;
    api<Partner[]>('/content/partners').then((r) => setNewPartners(countNew(r))).catch(() => undefined); // no number is fine
  }, [seesPartners]);
  return (
    <div className="space-y-6">
      <PageTitle title="SEO & Partners" sub="Changes show on the website within a minute." />
      <div className="flex gap-2 text-sm">
        {tabs.map((t) => (
          <button key={t} onClick={() => setTab(t)} className={`rounded-full px-3 py-1 capitalize ${tab === t ? 'bg-ink text-white' : 'bg-white ring-1 ring-slate-200'}`}>
            {t === 'texts' ? 'Text & SEO' : t === 'hero' ? 'Home numbers' : t === 'logos' ? 'Partner logos' : t === 'activity' ? 'Pop-up activity' : t}
            {t === 'partners' && newPartners > 0 && (
              <span className="ml-1.5 inline-block min-w-[20px] rounded-full bg-red-600 px-1.5 text-center text-[11px] font-bold leading-5 text-white">
                {newPartners > 99 ? '99+' : newPartners}
                <span className="sr-only"> new</span>
              </span>
            )}
          </button>
        ))}
      </div>
      {tab === 'texts' && <Texts />}
      {tab === 'hero' && <HeroAdmin />}
      {tab === 'logos' && <PartnerLogosAdmin />}
      {tab === 'activity' && <ActivityAdmin />}
      {tab === 'partners' && <Partners onCount={setNewPartners} />}
    </div>
  );
}

function Texts() {
  const [rows, setRows] = useState<TextRow[] | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const load = useCallback(() => {
    setLoadErr(null);
    api<TextRow[]>('/content/texts').then((r) => setRows(r.filter((x) => !x.key.startsWith('koko.')))).catch(setLoadErr);
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  async function save(key: string, value: string | null) {
    try {
      await api(`/content/texts/${key}`, { method: 'PUT', body: { value } });
      setMsg({ ok: true, text: value === null ? 'Back to the default text.' : 'Saved.' });
      load();
    } catch (e) {
      setMsg({ ok: false, text: e instanceof ApiFailure ? e.message : 'Could not save.' });
    }
  }

  // Only when nothing has loaded yet: after a save, the boxes (and what is typed in them) stay
  if (rows === null) return loadErr ? <LoadError error={loadErr} onRetry={load} /> : <Loading />;
  return (
    <div className="space-y-3">
      <Msg msg={msg} />
      {loadErr != null && <LoadError error={loadErr} onRetry={load} />}
      {rows.map((r) => (
        <TextEditor key={r.key} row={r} onSave={save} />
      ))}
    </div>
  );
}

function TextEditor({ row, onSave }: { row: TextRow; onSave: (k: string, v: string | null) => void }) {
  const [v, setV] = useState(row.value);
  useEffect(() => setV(row.value), [row.value]);
  const isSeo = /^(coffee.)?seo./.test(row.key); // the coffee-only versions too
  const limit = row.key.endsWith('.title') ? 60 : row.key.endsWith('.description') ? 160 : 0;
  return (
    <div className="card space-y-2 p-4">
      <div className="flex items-center gap-2">
        <label className="text-sm font-semibold" htmlFor={row.key}>{row.label}</label>
        {isSeo && <Pill value="ok" label="Google" />}
        {row.changed && <Pill value="pending" label="edited" />}
        {limit > 0 && <span className={`ml-auto text-xs ${v.length > limit ? 'text-red-700' : 'text-slate-500'}`}>{v.length}/{limit} letters</span>}
      </div>
      <textarea id={row.key} value={v} onChange={(e) => setV(e.target.value)} rows={v.length > 120 ? 3 : 2} className="input" />
      <div className="flex gap-2">
        <button disabled={v === row.value} onClick={() => onSave(row.key, v)} className="btn-dark py-1">Save</button>
        {row.changed && <button onClick={() => onSave(row.key, null)} className="btn-ghost py-1">Back to default</button>}
      </div>
    </div>
  );
}

function Partners({ onCount }: { onCount: (n: number) => void }) {
  const [rows, setRows] = useState<Partner[] | null>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const toast = useToast();
  const load = useCallback(() => {
    setLoadErr(null);
    api<Partner[]>('/content/partners')
      .then((r) => {
        setRows(r);
        onCount(countNew(r));
      })
      .catch(setLoadErr);
  }, [onCount]);
  useEffect(() => {
    load();
  }, [load]);
  async function setStatus(p: Partner, status: string) {
    try {
      await api(`/content/partners/${p.id}/status`, { method: 'POST', body: { status } });
      load();
    } catch (e) {
      toast(e instanceof ApiFailure ? e.message : 'Could not save. Please try again.', 'error');
    }
  }
  if (loadErr) return <LoadError error={loadErr} onRetry={load} />;
  if (rows === null) return <Loading />;
  return (
    <div className="space-y-2">
      {rows.length === 0 && <p className="card p-4 text-sm text-slate-500">No partner applications yet.</p>}
      {rows.map((p) => (
        <div key={p.id} className="card space-y-1 p-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">{p.name}</span>
            <span className="text-slate-500">{p.company && `${p.company} · `}{partnerLabel(p.partner_type)} · {p.country}</span>
            <Pill value={p.status === 'new' ? 'pending' : p.status} label={p.status} />
            <span className="ml-auto text-xs text-slate-400">{fmtIST(p.created_at)} IST</span>
          </div>
          <p><a href={`mailto:${p.email}`} className="underline">{p.email}</a>{p.phone && ` · ${p.phone}`}</p>
          {p.message && <p className="text-slate-600">“{p.message}”</p>}
          {p.status === 'new' && (
            <div className="flex gap-2 pt-1">
              <button onClick={() => setStatus(p, 'approved')} className="btn-dark py-1">Approve</button>
              <button onClick={() => setStatus(p, 'rejected')} className="btn-ghost py-1">Reject</button>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
