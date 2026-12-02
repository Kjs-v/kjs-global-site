'use client';
// Admin > Website builder > Client packs: the packs we make for clients, shown in the home page carousel and the
// "Packs we make" grid. A pack shows on the website only when it is on AND has a photo.
import { useCallback, useEffect, useState } from 'react';
import { api, ApiFailure, upload, type StoredFile } from '@/shared/lib/api';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { useToast } from '@/shared/ui/Toast';
import { Msg, Pill } from '@/shared/ui/ui';
import type { AdminPack, AdminPacks } from './api';

type Note = { ok: boolean; text: string } | null;
const fail = (e: unknown, fallback: string) => (e instanceof ApiFailure ? e.message : fallback);

async function uploadPhoto(file: File): Promise<StoredFile> {
  const form = new FormData();
  form.append('owner_type', 'website');
  form.append('owner_id', 'client-packs');
  form.append('is_public', 'true');
  form.append('file', file);
  return upload<StoredFile>('/files', form);
}

export default function PacksAdmin() {
  const [data, setData] = useState<AdminPacks | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const reload = useCallback(() => {
    setErr(null);
    api<AdminPacks>('/admin/site-builder/packs').then(setData).catch(setErr);
  }, []);
  useEffect(reload, [reload]);
  const toast = useToast();
  const [msg, setMsg] = useState<Note>(null);
  const [busy, setBusy] = useState(false);
  const [photo, setPhoto] = useState<StoredFile | null>(null);

  if (err) return <LoadError error={err} onRetry={reload} />;
  if (!data) return <Loading />;
  const on = data.packs.filter((p) => p.is_active).length;
  const shown = data.packs.filter((p) => p.is_active && p.photo).length;

  /** The Add form's photo. A failed upload clears it (and the file box): the new pack never takes an older photo. */
  async function pickNewPhoto(input: HTMLInputElement) {
    const file = input.files?.[0];
    setPhoto(null);
    if (!file) return;
    setBusy(true);
    setMsg(null);
    try {
      setPhoto(await uploadPhoto(file));
    } catch (e) {
      input.value = '';
      setMsg({ ok: false, text: fail(e, 'Could not upload the photo.') });
    } finally {
      setBusy(false);
    }
  }
  /** A pack row's photo: errors show as a toast, next to where the admin clicked (not in the Add form). */
  async function changePhoto(p: AdminPack, file: File | undefined) {
    if (!file) return;
    setBusy(true);
    try {
      const f = await uploadPhoto(file);
      await patch(p, { photo_file_id: f.id });
    } catch (e) {
      toast(fail(e, 'Could not upload the photo.'), 'error');
    } finally {
      setBusy(false);
    }
  }
  async function add(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!data) return;
    if (busy) return setMsg({ ok: false, text: 'Please wait: the photo is still uploading.' });
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
    setBusy(true); // one save at a time: a double click must not add the pack twice
    try {
      // At the limit a new pack is added switched off (a draft to switch on later), never refused
      const full = on >= data.max_packs;
      await api('/admin/site-builder/packs', { method: 'POST', body: {
        name: f.name, client: f.client ?? '', photo_file_id: photo?.id ?? null, is_active: !full,
        sort_order: Math.min(10000, Math.max(0, Math.round(Number(f.sort_order) || 0))),
      } });
      setMsg({ ok: true, text: full ? `Pack added, switched off: ${data.max_packs} packs are already on.` : 'Pack added.' });
      form.reset();
      setPhoto(null);
      reload();
    } catch (e2) {
      setMsg({ ok: false, text: fail(e2, 'Could not save.') });
    } finally {
      setBusy(false);
    }
  }
  async function patch(p: AdminPack, body: Partial<AdminPack>) {
    try { await api(`/admin/site-builder/packs/${p.id}`, { method: 'PATCH', body }); reload(); }
    catch (e) { toast(fail(e, 'Could not change it. Please try again.'), 'error'); }
  }
  async function remove(p: AdminPack) {
    if (!confirm(`Delete the pack "${p.name}"?`)) return;
    try { await api(`/admin/site-builder/packs/${p.id}`, { method: 'DELETE' }); reload(); }
    catch (e) { toast(fail(e, 'Could not delete it. Please try again.'), 'error'); }
  }

  return (
    <div className="space-y-4">
      <p className="text-xs text-slate-500">
        {on} of at most {data.max_packs} switched on; {shown} shown on the website (a pack needs a photo).
        {' '}Photos: PNG with a transparent background looks best. They are made smaller automatically.
      </p>
      <form method="post" onSubmit={add} className="card grid gap-3 p-4 md:grid-cols-6">
        <div className="md:col-span-2"><label className="label" htmlFor="pk-name">Pack name</label>
          <input id="pk-name" name="name" required minLength={2} maxLength={data.name_max} className="input" placeholder="Nescafé Sunrise" /></div>
        <div><label className="label" htmlFor="pk-client">Client</label>
          <input id="pk-client" name="client" maxLength={data.client_max} className="input" placeholder="Nestlé" /></div>
        <div className="md:col-span-2">
          <label className="label" htmlFor="pk-photo">Photo</label>
          <input id="pk-photo" type="file" accept="image/png,image/jpeg,image/webp" disabled={busy} onChange={(e) => pickNewPhoto(e.target)} className="block w-full text-xs" />
          {photo && <p className="mt-1 text-xs text-slate-500">Uploaded: {photo.name}</p>}
        </div>
        <div><label className="label" htmlFor="pk-order">Order</label>
          <input id="pk-order" type="number" min={0} max={10000} step={1} name="sort_order" defaultValue={data.packs.length} className="input" /></div>
        <div className="flex items-end md:col-span-6"><button disabled={busy} className="btn-dark">Add pack</button></div>
        <div className="md:col-span-6"><Msg msg={msg} /></div>
      </form>
      <div className="card divide-y">
        {data.packs.length === 0 && <p className="p-4 text-sm text-slate-500">No packs yet.</p>}
        {data.packs.map((p) => (
          <div key={p.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
            <span className="flex h-14 w-12 items-center justify-center rounded bg-[#FFFFFF] p-1 ring-1 ring-slate-200">
              {/* eslint-disable-next-line @next/next/no-img-element -- admin preview of an uploaded photo */}
              {p.photo ? <img src={p.photo} alt="" className="max-h-full max-w-full object-contain" /> : <span className="text-[10px] text-slate-400">no photo</span>}
            </span>
            <span className="flex-1"><span className="font-medium">{p.name}</span>{p.client && <span className="text-slate-500"> · {p.client}</span>}</span>
            <span className="text-xs text-slate-500">order {p.sort_order}</span>
            <Pill value={p.is_active && p.photo ? 'ok' : 'off'} label={!p.is_active ? 'off' : p.photo ? 'on' : 'on, no photo: not shown'} />
            <span className="flex flex-wrap gap-3 text-xs">
              <label className="cursor-pointer underline">
                {p.photo ? 'Change photo' : 'Add photo'}
                <input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" disabled={busy}
                  onChange={(e) => { changePhoto(p, e.target.files?.[0]); e.target.value = ''; }} />
              </label>
              {p.photo && <button onClick={() => patch(p, { photo_file_id: null })} className="underline">Remove photo</button>}
              <button onClick={() => patch(p, { is_active: !p.is_active })} className="underline">{p.is_active ? 'Switch off' : 'Switch on'}</button>
              <button onClick={() => remove(p)} className="text-red-700 underline">Delete</button>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
