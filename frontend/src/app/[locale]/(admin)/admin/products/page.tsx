'use client';
// Products: show/hide whole categories, add, edit, hide/show products, and upload photos / spec sheets
// (tick "Show on website").
// No prices yet (backlog I3).
import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useFormDraft } from '@/shared/lib/useFormDraft';
import DraftNote from '@/shared/ui/DraftNote';
import FileList, { uploadOne } from '@/shared/ui/FileList';
import { useToast } from '@/shared/ui/Toast';
import { Msg, PageTitle, Pill } from '@/shared/ui/ui';
import { api, ApiFailure } from '@/shared/lib/api';
import { type AdminCategory, type Product } from '@/features/catalogue/api';
import CategoryPicker from '@/features/catalogue/CategoryPicker';
import { fieldProblems, itemsFromLines, itemsToLines, wordsFromText, wordsToText } from '@/features/catalogue/catalogue';

// The form's boxes by API field name, so a refusal names the box ("Blends, entry 2: ...")
const FIELD_LABELS: Record<string, string> = {
  category_slug: 'Category', name: 'Name', pack_formats: 'Pack formats', moq: 'Minimum order', description: 'Description',
  items: 'Items', image_path: 'Image path', offer_percent: 'Offer %', blends: 'Blends', bulk_sizes: 'Bulk sizes',
  pack_kinds: 'Pack kinds',
};
import LoadError, { errorText } from '@/shared/ui/LoadError';

type Row = Product & { is_active: boolean };

/** Is a form value the same as the saved one? Empty and null count as the same, and so do the two kinds of
 *  line break a text box may give. */
function same(a: unknown, b: unknown) {
  // Lists (the items) compare by their content, not by which array they are
  const norm = (v: unknown) => (typeof v === 'string' ? v.replace(/\r\n/g, '\n') : typeof v === 'object' && v !== null ? JSON.stringify(v) : v ?? '');
  return norm(a) === norm(b);
}

export default function AdminProducts() {
  // Every category, hidden ones too: a product in a hidden category can still be edited without moving it
  const [cats, setCats] = useState<AdminCategory[]>([]);
  const [products, setProducts] = useState<Row[]>([]);
  const [editing, setEditing] = useState<Row | null>(null);
  const [filesFor, setFilesFor] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const [catBusy, setCatBusy] = useState(false); // a category switch is being saved
  const toast = useToast();
  // What was typed is kept for draft_hours: one draft for a new product, one per product edited (never the photo).
  // Waits for the categories, or the Category list would have nothing to pick the drafted one from.
  const formEl = useRef<HTMLFormElement>(null);
  const draft = useFormDraft(editing ? `edit-product-${editing.id}` : 'new-product', formEl, { ready: cats.length > 0, version: editing?.id ?? 'new' });
  // On the public site? Unknown until the categories have loaded: then no (no View link to a page that may 404)
  const catVisible = (slug: string) => cats.some((c) => c.slug === slug && c.visible);

  const load = useCallback(() => {
    setLoadErr(null);
    api<AdminCategory[]>('/admin/categories').then(setCats).catch(setLoadErr);
    api<Row[]>('/admin/products').then(setProducts).catch(setLoadErr);
  }, []);
  // After a category switch: only the categories, and a failure is a message, not the error page
  // (that would unmount the product form and lose an unsaved edit)
  const reloadCategories = () =>
    api<AdminCategory[]>('/admin/categories').then(setCats)
      .catch(() => toast('Could not refresh the categories. Reload the page to see the latest.', 'error'));
  useEffect(() => {
    load();
  }, [load]);

  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const { photo, items_text, blends, bulk_sizes, pack_kinds, ...f } = Object.fromEntries(new FormData(form));
    const items = itemsFromLines(String(items_text ?? ''));
    if ('error' in items) return setMsg({ ok: false, text: items.error });
    const body: Record<string, unknown> = {
      ...f, private_label: f.private_label === 'on', is_best_seller: f.is_best_seller === 'on',
      offer_percent: f.offer_percent ? Number(f.offer_percent) : null, // empty = no offer
      items: items.items,
      blends: wordsFromText(String(blends ?? '')), bulk_sizes: wordsFromText(String(bulk_sizes ?? '')),
      pack_kinds: wordsFromText(String(pack_kinds ?? '')),
    };
    try {
      if (editing) {
        // Only the fields changed in this form are sent (the PATCH changes only what it gets). So saving
        // can't undo what another admin changed in the meantime in a field we didn't touch, and
        // hidden / shown is never sent: an edit never shows a product someone hid.
        const before = editing as unknown as Record<string, unknown>;
        const changed = Object.fromEntries(Object.entries(body).filter(([k, v]) => !same(v, before[k])));
        if (Object.keys(changed).length === 0) {
          setMsg(null);
          draft.clear();
          setEditing(null);
          toast('Nothing changed');
          return;
        }
        await api(`/admin/products/${editing.id}`, { method: 'PATCH', body: changed });
        setMsg(null);
        toast(`Saved "${f.name}". The website shows it within a minute if its category is shown`);
        draft.clear();
        setEditing(null);
      } else {
        const added = await api<Product>('/admin/products', { method: 'POST', body });
        setMsg(null);
        draft.clear();
        // The product is saved: clear the form now, so typing the next product while the photo
        // uploads isn't wiped when the upload finishes.
        form.reset();
        // The photo needs the product to exist first (it's filed under the product's slug), so it goes
        // up after the product is saved, ticked "Show on website". If it fails, the product stays saved.
        if (photo instanceof File && photo.size > 0) {
          try {
            await uploadOne('product', added.slug, photo, true);
          } catch (err) {
            toast(`Added "${f.name}", but the photo didn't upload${err instanceof ApiFailure ? ` (${err.message})` : ''}. Add it from Photos & files`, 'error');
            load();
            return;
          }
        }
        // Not from `cats`: it was read when this save started and may be out of date by now
        toast(`Added "${f.name}". The website shows it within a minute if its category is shown`);
        load();
        return;
      }
      // An edit was saved: no form.reset() here. setEditing(null) already draws a fresh "new product" form (key),
      // and resetting the old one would put its old values back just as it goes: they'd be kept as this product's
      // draft, and "Draft restored" would undo the edit the next time it opens.
      load();
    } catch (err) {
      setMsg({ ok: false, text: err instanceof ApiFailure ? (fieldProblems(err.body?.details, FIELD_LABELS) ?? err.message) : 'Could not save.' });
    }
  }

  /** Switch categories on or off: one request each (only the switch is sent; subcategories keep their own switch and
   *  follow the parent on the website), then one message and a reload. One at a time: a second click waits. */
  async function setCategories(list: AdminCategory[], on: boolean) {
    if (catBusy || list.length === 0) return;
    setCatBusy(true);
    let done = 0;
    try {
      for (const c of list) {
        // The reply says whether the website really shows it: a subcategory switched on stays hidden while its
        // parent is hidden
        const now = await api<AdminCategory>(`/admin/categories/${c.id}`, { method: 'PATCH', body: { is_active: on } });
        done += 1;
        if (list.length === 1) {
          const parent = cats.find((x) => x.slug === now.parent);
          toast(now.visible ? `${c.name} is shown on the website within a minute`
            : now.is_active && parent ? `${c.name} is switched on, but stays hidden while ${parent.name} is hidden`
            : `${c.name} is hidden on the website within a minute`);
        }
      }
      if (list.length > 1) toast(`${done} categories ${on ? 'shown' : 'hidden'} on the website within a minute`);
    } catch (err) {
      toast(errorText(err, 'Could not change it. Please try again.'), 'error');
      if (done) toast(`${done} of ${list.length} were changed before that.`, 'error');
    } finally {
      // Always reload, and only then unlock: until the fresh list is back the ticks show the old state, and a quick
      // second click would send the same change again (or "All categories" the wrong set). reloadCategories never
      // throws (a failed reload is a message), so the list always unlocks.
      await reloadCategories();
      setCatBusy(false);
    }
  }

  async function toggleHidden(p: Row) {
    // Only hidden / shown is sent (an edit changes only what it sends), so this can't undo a change made
    // since the list loaded, in another tab or by someone else
    try {
      await api(`/admin/products/${p.id}`, { method: 'PATCH', body: { is_active: !p.is_active } });
      load();
    } catch (err) {
      toast(errorText(err, 'Could not change it. Please try again.'), 'error');
    }
  }

  // Without the categories the form can't be filled in (and an edit would send an empty category)
  if (loadErr) return <LoadError error={loadErr} onRetry={load} />;
  const e = editing;
  return (
    <div className="space-y-6">
      <PageTitle title="All Products" sub="Changes show on the website within a minute." />
      <CategoryPicker cats={cats} products={products} busy={catBusy} onSet={setCategories} />
      <form ref={formEl} method="post" key={e?.id ?? 'new'} onSubmit={save} className="card grid gap-3 p-5 md:grid-cols-2">
        <h2 className="font-semibold md:col-span-2">{e ? `Edit: ${e.name}` : 'Add a product'}</h2>
        <DraftNote draft={draft} className="md:col-span-2" />
        <div><label className="label">Category</label>
          <select name="category_slug" defaultValue={e?.category_slug} className="input" required>{cats.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}</select>
        </div>
        <div><label className="label">Name</label><input name="name" defaultValue={e?.name} required minLength={2} className="input" placeholder="Instant Coffee 3-in-1 Stick" /></div>
        <div><label className="label">Pack formats</label><input name="pack_formats" defaultValue={e?.pack_formats} className="input" placeholder="Stick pack 18 g, Pouch 1 kg" /></div>
        <div><label className="label">Minimum order</label><input name="moq" defaultValue={e?.moq} className="input" placeholder="100,000 units" /></div>
        <div className="md:col-span-2"><label className="label">Description</label><textarea name="description" defaultValue={e?.description} rows={3} className="input" /></div>
        <div className="md:col-span-2">
          <label className="label" htmlFor="items_text">Items (one per line: item no | variant | weight | pieces per box | per case)</label>
          <textarea id="items_text" name="items_text" defaultValue={itemsToLines(e?.items)} rows={4} className="input font-mono" placeholder={'801 | Hazelnut | 25 g | 24 | 6\n802 |  | 40 g | 12 | 8'} />
        </div>
        {/* The new website's product page (D3): short entries split by commas */}
        <div><label className="label" htmlFor="pack_kinds">Pack kinds (comma separated)</label>
          <input id="pack_kinds" name="pack_kinds" defaultValue={wordsToText(e?.pack_kinds)} className="input" placeholder="Stick pack, Sachet, Jar, Pouch" /></div>
        <div><label className="label" htmlFor="blends">Blends (comma separated)</label>
          <input id="blends" name="blends" defaultValue={wordsToText(e?.blends)} className="input" placeholder="Classic, Strong, Gold" /></div>
        <div className="md:col-span-2"><label className="label" htmlFor="bulk_sizes">Bulk sizes (comma separated)</label>
          <input id="bulk_sizes" name="bulk_sizes" defaultValue={wordsToText(e?.bulk_sizes)} className="input" placeholder="25 kg bag, 500 kg tote" /></div>
        {e ? (
          // Old products keep their picture path; new photos go in through "Photos & files" below
          <div><label className="label">Image path (optional; or upload a photo in Photos & files)</label><input name="image_path" defaultValue={e.image_path} className="input" placeholder="/images/products/coffee-stick.jpg" /></div>
        ) : (
          <div><label className="label" htmlFor="photo">Photo (optional; shown on the website)</label><input id="photo" name="photo" type="file" accept="image/*" className="input" /></div>
        )}
        <div>
          <label className="label" htmlFor="offer_percent">Offer % (optional): shows &quot;Up to X% OFF&quot;</label>
          <input id="offer_percent" name="offer_percent" type="number" min={1} max={90} step={1} defaultValue={e?.offer_percent ?? ''} className="input" placeholder="Leave empty for no offer" />
        </div>
        <div className="flex items-end gap-4 text-sm">
          <label className="flex items-center gap-2"><input type="checkbox" name="private_label" defaultChecked={e ? e.private_label : true} /> Private label</label>
          <label className="flex items-center gap-2"><input type="checkbox" name="is_best_seller" defaultChecked={e?.is_best_seller} /> Best seller</label>
        </div>
        <div className="md:col-span-2"><Msg msg={msg} /></div>
        <div className="flex gap-2 md:col-span-2">
          <button className="btn-dark">{e ? 'Save changes' : 'Add product'}</button>
          {e && <button type="button" onClick={() => { draft.clear(); setEditing(null); }} className="btn-ghost">Cancel</button>}
        </div>
      </form>

      <div className="card divide-y">
        {products.length === 0 && <p className="p-4 text-sm text-slate-500">No products yet.</p>}
        {products.map((p) => (
          <div key={p.id} className="space-y-2 p-3 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{p.name}</span>
              <span className="text-slate-500">· {p.category_name}{p.is_best_seller ? ' · best seller' : ''}{p.offer_percent ? ` · up to ${p.offer_percent}% off` : ''}</span>
              {!p.is_active && <Pill value="off" label="hidden" />}
              {p.is_active && cats.some((c) => c.slug === p.category_slug && !c.visible) && <Pill value="off" label="category hidden" />}
              <span className="ml-auto flex gap-3 text-xs">
                {/* Not before the categories load: the form's category list would be empty and save the wrong one */}
                <button disabled={cats.length === 0} onClick={() => { setEditing(p); window.scrollTo({ top: 0, behavior: 'smooth' }); }} className="underline disabled:opacity-50">Edit</button>
                <button onClick={() => setFilesFor(filesFor === p.slug ? null : p.slug)} className="underline">Photos & files</button>
                <button onClick={() => toggleHidden(p)} className="underline">{p.is_active ? 'Hide' : 'Show'}</button>
                {p.is_active && catVisible(p.category_slug) && <Link href={`/products/${p.slug}`} target="_blank" className="underline">View</Link>}
              </span>
            </div>
            {filesFor === p.slug && <FileList ownerType="product" ownerId={p.slug} publicToggle />}
          </div>
        ))}
      </div>
    </div>
  );
}
