'use client';
import { access } from "./access";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "./api";
import type { BlockEntry } from "./types";
import { Head } from "./head";
import { Empty, ErrorBox, errMsg } from "./ui";

const TYPES: { id: BlockEntry["type"]; label: string; hint: string }[] = [
  { id: "customer", label: "Existing customer", hint: "Company name or website, e.g. Nestle" },
  { id: "competitor", label: "Competitor", hint: "Company name or website" },
  { id: "manufacturer", label: "Manufacturer (not a buyer)", hint: "Company name or website" },
  { id: "domain", label: "Website domain", hint: "e.g. example.com" },
  { id: "keyword", label: "Keyword", hint: "Any lead mentioning it is skipped" },
];

export function BlockList({ top, title, sub, tabs }: { top?: ReactNode; title: string; sub: string; tabs?: ReactNode }) {
  const [items, setItems] = useState<BlockEntry[] | null>(null);
  const [type, setType] = useState<BlockEntry["type"]>("customer");
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const load = () => api.blocklist().then(setItems).catch((e) => setError(errMsg(e)));
  useEffect(() => { load(); }, []);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    try {
      setError(null);
      await api.addBlock({ type, value: value.trim(), note: null });
      setValue("");
      load();
    } catch (err) {
      setError(errMsg(err));
    }
  }

  return (
    <section className="ld-stack">
      <Head title={title} sub={sub}>{top}</Head>
      {tabs}
      <ErrorBox error={error} />
      {access().manage && <form className="ld-card ld-block-form" onSubmit={add}>
        <label className="ld-field">Type
          <select value={type} onChange={(e) => setType(e.target.value as BlockEntry["type"])}>{TYPES.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}</select>
        </label>
        <label className="ld-field ld-grow">Value
          <input required value={value} onChange={(e) => setValue(e.target.value)} placeholder={TYPES.find((t) => t.id === type)!.hint} />
        </label>
        <button className="ld-btn ld-btn-gold" type="submit">Add</button>
      </form>}
      {items && !items.length && <Empty>Nothing blocked yet. Add your existing customers and competitors.</Empty>}
      {items && items.length > 0 && (
        <div className="ld-card ld-table-wrap">
          <table className="ld-table">
            <thead><tr><th scope="col">Type</th><th scope="col">Value</th><th scope="col"><span className="ld-sr">Actions</span></th></tr></thead>
            <tbody>{items.map((b) => (
              <tr key={b.id}><td>{TYPES.find((t) => t.id === b.type)?.label}</td><th scope="row" className="ld-name">{b.value}</th>
                <td className="ld-right">{access().manage && <button type="button" className="ld-btn ld-btn-sm" onClick={() => api.deleteBlock(b.id).then(load).catch((e) => setError(errMsg(e)))}>Remove</button>}</td></tr>
            ))}</tbody>
          </table>
        </div>
      )}
      <p className="ld-muted">Companies that asked not to be contacted are kept on a separate opt-out list and never come back either.</p>
    </section>
  );
}
