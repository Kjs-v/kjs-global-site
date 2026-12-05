"use client";

import { useEffect, useRef, useState } from "react";
import { api, type CompanyCount, type Customer, type ImportResult, type Me, type Selection } from "./api";
import { cx, Icon } from "./ui";
import type { Toast } from "./MailApp";

const PAGE = 100;

type Props = {
  me: Me; selection: Selection; setSelection: (s: Selection) => void;
  toast: Toast; onChange: () => void; custVersion: number;
};

function resultText(r: ImportResult) {
  return `✓ Added ${r.added}` +
    (r.duplicates ? `, ${r.duplicates} already in your list` : "") +
    (r.invalid_count ? `, ${r.invalid_count} not valid (e.g. ${r.invalid.slice(0, 3).join(", ")})` : "") +
    (r.unsubscribed ? `, ${r.unsubscribed} unsubscribed (they won't be emailed)` : "") + ".";
}

export default function CustomersTab({ me, selection, setSelection, toast, onChange, custVersion }: Props) {
  const [items, setItems] = useState<Customer[]>([]);
  const [total, setTotal] = useState(0);
  const [companies, setCompanies] = useState<CompanyCount[]>([]);
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const [one, setOne] = useState({ name: "", email: "", company: "" });
  const [paste, setPaste] = useState("");
  const [pasteCompany, setPasteCompany] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  const fileIn = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const t = setTimeout(() => {
      api.get<{ total: number; items: Customer[] }>(`/customers?q=${encodeURIComponent(q)}&offset=${page * PAGE}&limit=${PAGE}`)
        .then((r) => {
          setItems(r.items);
          setTotal(r.total);
          // fewer customers now (removed): go back to the last page that still has some
          const last = Math.max(0, Math.ceil(r.total / PAGE) - 1);
          if (page > last) setPage(last);
        }).catch((e) => toast("bad", e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [q, page, custVersion, toast]);
  useEffect(() => {
    api.get<CompanyCount[]>("/customers/companies").then(setCompanies).catch(() => null);
  }, [custVersion]);

  const exCo = new Set(selection.excludeCompanies);
  const exIds = new Set(selection.excludeIds.map((x) => x.id));
  const lines = paste.split(/\r?\n/).filter((l) => l.trim()).length;

  async function run(fn: () => Promise<ImportResult>) {
    setBusy(true);
    try {
      const r = await fn();
      toast(r.added ? "ok" : "warn", resultText(r));
      onChange();
      return true;
    } catch (e) {
      toast("bad", (e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function addOne() {
    if (!one.email.trim()) { toast("warn", "Type an email first."); return; }
    if (await run(() => api.post<ImportResult>("/customers", one))) setOne({ name: "", email: "", company: "" });
  }
  async function addPasted() {
    if (!paste.trim()) { toast("warn", "Paste some emails first."); return; }
    if (lines > me.limits.max_paste_lines) { toast("warn", `Paste at most ${me.limits.max_paste_lines} lines at a time.`); return; }
    if (await run(() => api.post<ImportResult>("/customers/paste", { text: paste, default_company: pasteCompany }))) setPaste("");
  }
  async function uploadSheet(f: File) {
    const fd = new FormData();
    fd.append("file", f);
    fd.append("default_company", pasteCompany);
    await run(() => api.post<ImportResult>("/customers/upload", fd));
  }
  async function remove(id: number) {
    try {
      await api.del(`/customers/${id}`);
      // a removed customer must not stay on the "left out" list, or the Write tab counts them twice
      if (exIds.has(id)) setSelection({ ...selection, excludeIds: selection.excludeIds.filter((x) => x.id !== id) });
    } catch (e) {
      toast("bad", (e as Error).message);
    }
    onChange();
  }
  async function removeAll() {
    setConfirmClear(false);
    try {
      await api.del("/customers");
    } catch (e) {
      toast("bad", (e as Error).message); // nothing was removed: keep everyone's ticks as they were
      onChange();
      return;
    }
    setSelection({ excludeCompanies: [], excludeIds: [] });
    setPage(0);
    toast("ok", "All your customers were removed.");
    onChange();
  }

  function toggleCompany(name: string) {
    setSelection({
      ...selection,
      excludeCompanies: exCo.has(name) ? selection.excludeCompanies.filter((c) => c !== name) : [...selection.excludeCompanies, name],
    });
  }
  function toggleOne(c: Customer) {
    setSelection({
      ...selection,
      excludeIds: exIds.has(c.id) ? selection.excludeIds.filter((x) => x.id !== c.id) : [...selection.excludeIds, { id: c.id, company: c.company }],
    });
  }

  const pages = Math.max(1, Math.ceil(total / PAGE));

  return (
    <div className={cx("pane")}>
      <div className={cx("flex")}>
        <button className={cx("btn primary")} type="button" disabled={busy} onClick={() => fileIn.current?.click()}><Icon name="upload" />Upload Excel / CSV</button>
        <input type="file" ref={fileIn} accept=".xlsx,.xlsm,.csv,.txt" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadSheet(f); e.target.value = ""; }} />
        <span className={cx("small")}>Sheet with <b>name</b>, <b>email</b> and <b>company</b> columns (any order).</span>
      </div>

      {companies.length > 0 && (
        <div className={cx("flex")}>
          <span className={cx("small")}><b>Send to companies:</b></span>
          {companies.map((c) => {
            const on = !exCo.has(c.company);
            return (
              <button key={c.company} type="button" className={cx("comp")} aria-pressed={on} onClick={() => toggleCompany(c.company)}>
                {on ? "✓ " : ""}{c.company || "No company"} ({c.count})
              </button>
            );
          })}
        </div>
      )}

      <div className={cx("addRow")}>
        <input placeholder="Name" value={one.name} onChange={(e) => setOne({ ...one, name: e.target.value })} onKeyDown={(e) => e.key === "Enter" && addOne()} />
        <input placeholder="Email" value={one.email} onChange={(e) => setOne({ ...one, email: e.target.value })} onKeyDown={(e) => e.key === "Enter" && addOne()} />
        <input placeholder="Company" value={one.company} onChange={(e) => setOne({ ...one, company: e.target.value })} onKeyDown={(e) => e.key === "Enter" && addOne()} />
        <button className={cx("btn")} type="button" disabled={busy} onClick={addOne}>Add one</button>
      </div>

      <div className={cx("paste")}>
        <b className={cx("flex")}><Icon name="list" />Add many at once (500+)</b>
        <span className={cx("small")}>Paste one customer per line, straight from Excel or typed as <b>name, email, company</b>. Just emails also work, even many on one line.</span>
        <textarea aria-label="Paste customers" value={paste} onChange={(e) => setPaste(e.target.value)}
                  placeholder={"Asha Verma, asha@example.com, Sunrise Traders\nrohit@example.com\nfatima@example.com, imran@example.com"} />
        <div className={cx("flex")}>
          <input value={pasteCompany} onChange={(e) => setPasteCompany(e.target.value)} placeholder="Company for lines without one (optional)" />
          <button className={cx("btn primary")} type="button" disabled={busy} onClick={addPasted}>{busy ? "Adding…" : "Add all"}</button>
          {lines > 0 && <span className={cx("small")}>{lines} line{lines > 1 ? "s" : ""} ready</span>}
        </div>
      </div>

      <div className={cx("flex")}>
        <input className={cx("in")} style={{ maxWidth: 320 }} placeholder="Search name, email or company" value={q}
               onChange={(e) => { setQ(e.target.value); setPage(0); }} />
        <span className={cx("small")}><b>{total}</b> customer{total === 1 ? "" : "s"}</span>
        {selection.excludeIds.length > 0 && <span className={cx("small")}>· {selection.excludeIds.length} unticked</span>}
        <span style={{ marginLeft: "auto" }} />
        {me.customers > 0 && <button className={cx("btn link danger")} type="button" onClick={() => setConfirmClear(true)}>Remove all</button>}
      </div>

      {items.length === 0 ? (
        <div className={cx("empty")}>{q ? "No customer matches that search." : "No customers yet. Upload a sheet or paste emails above."}</div>
      ) : (
        <div className={cx("tbl")}>
          <table>
            <thead><tr><th>Send</th><th>Name</th><th>Email</th><th>Company</th><th>Added by</th><th>Status</th><th /></tr></thead>
            <tbody>
              {items.map((c) => {
                const on = !exCo.has(c.company) && !exIds.has(c.id) && !c.unsubscribed;
                return (
                  <tr key={c.id}>
                    <td><input type="checkbox" checked={on} disabled={c.unsubscribed || exCo.has(c.company)}
                               aria-label={`Send to ${c.email}`} onChange={() => toggleOne(c)} /></td>
                    <td>{c.name}</td><td>{c.email}</td><td>{c.company}</td>
                    <td className={cx("small")}>{c.source}</td>
                    <td>{c.unsubscribed ? <span className={cx("tag t-warn")}>Unsubscribed</span> : <span className={cx("tag t-ok")}>OK</span>}</td>
                    <td><button className={cx("btn link")} type="button" onClick={() => remove(c.id)}>Remove</button></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {pages > 1 && (
        <div className={cx("flex")}>
          <button className={cx("btn")} type="button" disabled={page === 0} onClick={() => setPage(page - 1)}>← Previous</button>
          <span className={cx("small")}>Page {page + 1} of {pages}</span>
          <button className={cx("btn")} type="button" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next →</button>
        </div>
      )}

      {confirmClear && (
        <div className={cx("modal")} role="dialog" aria-modal="true" onClick={(e) => { if (e.target === e.currentTarget) setConfirmClear(false); }}>
          <div className={cx("sheet")}>
            <h2>Remove all {me.customers} customers?</h2>
            <p className={cx("small")} style={{ margin: 0 }}>Only your own list is cleared. Emails already sent and their history stay.</p>
            <div className={cx("flex")} style={{ justifyContent: "flex-end" }}>
              <button className={cx("btn")} type="button" onClick={() => setConfirmClear(false)}>Keep them</button>
              <button className={cx("btn primary")} type="button" onClick={removeAll}>Yes, remove all</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
