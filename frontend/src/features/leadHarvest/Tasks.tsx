'use client';
// Search tasks (design boards "Search tasks and run log" and "New search task (simple)"). A task tells the agent who
// to look for. The form asks 4 plain questions (products, countries, who, how often) and fills in the lead platform's
// task from the answers; everything else has a good default under "More options". Only harvest.manage changes tasks.
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { access } from "./access";
import { api } from "./api";
import { FAIR_MARKETS, fromFair } from "./fairMarkets";
import { Head } from "./head";
import type { Run, Task } from "./types";
import { Empty, ErrorBox, errMsg, fmtDate, fromList, toList } from "./ui";

// ---------- The 4 questions ----------

/** What KJS sells, by factory unit: picking a product picks its unit. Stored lower case, as the agent matches it. */
const GROUPS = [
  { unit: "unit2" as const, label: "Biscuits and sweets · Unit 2", items: ["Wafers", "Biscuits", "Chocolate", "Cakes", "Marshmallow", "Confectionery", "Snacks"] },
  { unit: "unit1" as const, label: "Coffee and drinks · Unit 1", items: ["Coffee", "Instant coffee", "Coffee premix", "Stick packs"] },
];
const COUNTRY: Record<string, string> = {
  AE: "UAE", SA: "Saudi Arabia", OM: "Oman", QA: "Qatar", KW: "Kuwait", BH: "Bahrain", NG: "Nigeria", GH: "Ghana",
  CI: "Ivory Coast", KE: "Kenya", TZ: "Tanzania", UG: "Uganda", DE: "Germany", GB: "UK", NL: "Netherlands", FR: "France",
  ZA: "South Africa", US: "USA",
};
const REGIONS = [
  { label: "Gulf (6)", cs: ["AE", "SA", "OM", "QA", "KW", "BH"] },
  { label: "West Africa", cs: ["NG", "GH", "CI"] },
  { label: "East Africa", cs: ["KE", "TZ", "UG"] },
  { label: "Europe", cs: ["DE", "GB", "NL", "FR"] },
];
const WHO = {
  bulk: { label: "Importers and distributors", hint: "Companies that buy in bulk and sell on.", tag: "Recommended", buyers: ["importer", "distributor", "wholesaler"] },
  shops: { label: "Shops and supermarkets", hint: "Retail chains and stores that may want private label.", tag: "", buyers: ["retail_chain", "retailer"] },
  now: { label: "Buyers asking right now", hint: "Buy requests and tenders posted online.", tag: "Fewer, but hot", buyers: ["importer", "distributor", "wholesaler", "retail_chain"] },
};
type Who = keyof typeof WHO;
const OFTEN = [{ m: 1440, label: "Every day" }, { m: 4320, label: "Every 3 days" }, { m: 10080, label: "Every week" }];
const SIZES = [{ n: 10, label: "A few (10)" }, { n: 30, label: "Normal (30)" }, { n: 60, label: "Many (60)" }];
const ALL_FAIRS = ["anuga", "ism", "sial"];

const lower = (xs: string[]) => xs.map((x) => x.toLowerCase());
const ALL_PRODUCTS = GROUPS.flatMap((g) => lower(g.items));
const countryName = (c: string) => COUNTRY[c] ?? c;
const nice = (p: string) => GROUPS.flatMap((g) => g.items).find((x) => x.toLowerCase() === p) ?? p;
const list = (xs: string[]) => (xs.length < 2 ? xs[0] || "" : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);
const short = (xs: string[]) => (xs.length > 4 ? `${xs.slice(0, 3).join(", ")} and ${xs.length - 3} more` : list(xs));

/** The answers, and the rest of the task kept as it was (so editing a task changes only what the form shows). */
type Form = { task: Task; who: Who; fairs: boolean; name: string | null };

const EMPTY: Task = {
  name: "", products: ["wafers", "biscuits"], units: ["unit2"], locations: [], countries: ["AE", "SA"], buyer_types: WHO.bulk.buyers,
  languages: ["en"], keywords: [], exclude_keywords: ["job", "vacancy", "recipe"], sources: [], directory_urls: [], feed_urls: [], fairs: [],
  schedule_minutes: 1440, keep_rule: "all", keep_min_score: 70, min_score: 40, max_companies_per_run: 30, enabled: true,
};

const TEMPLATES: { label: string; hint: string; set: Partial<Task>; who: Who; fairs: boolean }[] = [
  { label: "Gulf wafer importers", hint: "Wafers, biscuits · 6 Gulf countries · daily", who: "bulk", fairs: true,
    set: { products: ["wafers", "biscuits"], countries: REGIONS[0].cs, schedule_minutes: 1440, languages: ["en", "ar"] } },
  { label: "Coffee distributors, Africa", hint: "Instant coffee, premix · West + East Africa · every 3 days", who: "bulk", fairs: false,
    set: { products: ["instant coffee", "coffee premix"], countries: [...REGIONS[1].cs, ...REGIONS[2].cs], schedule_minutes: 4320, languages: ["en", "fr"] } },
  { label: "Private label, Europe", hint: "Biscuits, chocolate · supermarkets · weekly", who: "shops", fairs: true,
    set: { products: ["biscuits", "chocolate"], countries: REGIONS[3].cs, schedule_minutes: 10080, languages: ["en", "de", "fr"] } },
  { label: "Tenders and buy requests", hint: "All products · Gulf + Africa · daily", who: "now", fairs: false,
    set: { products: ["wafers", "biscuits", "instant coffee"], countries: [...REGIONS[0].cs, ...REGIONS[1].cs], schedule_minutes: 1440 } },
];

/** An existing task read back into the answers. */
function toForm(t: Task): Form {
  const shops = t.buyer_types.includes("retail_chain") && !t.buyer_types.includes("importer");
  const now = t.sources.includes("news_feeds") && !t.sources.includes("osm");
  return { task: { ...t, fairs: t.fairs || [] }, who: now ? "now" : shops ? "shops" : "bulk", fairs: t.sources.includes("trade_fairs"), name: t.id ? t.name : null };
}

/** Where the agent looks, from the answers. Maps and company lists for importers and shops; web search always; the
 * buy-request feeds, list pages and trade fairs when the task has them. */
function sourcesOf(f: Form): string[] {
  const s = f.who === "now" ? ["web_search"] : ["osm", "wikidata", "web_search"];
  if (f.task.feed_urls.length) s.push("news_feeds");
  if (f.task.directory_urls.length) s.push("directory_pages");
  if (f.fairs) s.push("trade_fairs");
  return s;
}
const SOURCE_WORDS: Record<string, string> = {
  osm: "Business maps (cities under More options)", wikidata: "Company lists (Wikidata)", web_search: "Web search",
  news_feeds: "Tender and buy-request feeds", directory_pages: "Your list pages", trade_fairs: "Trade fair exhibitor lists",
};

/** Text box for a list. Shows exactly what was typed and passes the parsed list up. */
function ListInput({ value, onChange, multiline, ...rest }: {
  value: string[]; onChange: (v: string[]) => void; multiline?: boolean; placeholder?: string; rows?: number; id?: string;
}) {
  const [text, setText] = useState(() => (multiline ? value.join("\n") : fromList(value)));
  const parse = (s: string) => (multiline ? s.split("\n").map((x) => x.trim()).filter(Boolean) : toList(s));
  const change = (s: string) => { setText(s); onChange(parse(s)); };
  return multiline
    ? <textarea {...rest} value={text} onChange={(e) => change(e.target.value)} />
    : <input {...rest} value={text} onChange={(e) => change(e.target.value)} />;
}

function TaskForm({ initial, onDone }: { initial: Task; onDone: () => void }) {
  const [f, setF] = useState<Form>(() => toForm(initial));
  const [more, setMore] = useState(false);
  const [filled, setFilled] = useState(0); // bumps when a ready-made search fills the form, so text boxes show it
  const [extraCountry, setExtraCountry] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const t = f.task;
  const editing = !!t.id;
  const set = (p: Partial<Task>) => setF((x) => ({ ...x, task: { ...x.task, ...p } }));
  const flip = (key: "products" | "countries", v: string) => set({ [key]: t[key].includes(v) ? t[key].filter((x) => x !== v) : [...t[key], v] });
  const addAll = (key: "products" | "countries", vs: string[]) => {
    const all = vs.every((v) => t[key].includes(v));
    set({ [key]: all ? t[key].filter((x) => !vs.includes(x)) : [...t[key], ...vs.filter((v) => !t[key].includes(v))] });
  };
  const fill = (p: Partial<Task>, who: Who, fairs: boolean) => { setF((x) => ({ ...x, who, fairs, name: null, task: { ...x.task, ...p } })); setFilled((n) => n + 1); };

  // The units of the products picked; only your own product words: the units the task had
  const units = GROUPS.filter((g) => g.items.some((p) => t.products.includes(p.toLowerCase()))).map((g) => g.unit);
  const ready = t.products.length > 0 && t.countries.length > 0;
  const who = WHO[f.who];
  const src = sourcesOf(f);
  const often = OFTEN.find((o) => o.m === t.schedule_minutes)?.label.toLowerCase() ?? `every ${Math.round(t.schedule_minutes / 60)} hours`;
  const names = t.countries.map(countryName);
  const auto = ready ? `${nice(t.products[0])} ${f.who === "shops" ? "retailers" : f.who === "now" ? "requests" : "buyers"} – ${short(names)}` : "";
  const name = f.name ?? (editing ? t.name : auto);
  const countries = useMemo(() => [...new Set([...REGIONS.flatMap((r) => r.cs), "ZA", "US", ...t.countries])], [t.countries]);
  const products = [...GROUPS.map((g) => ({ ...g, items: lower(g.items) })), ...(t.products.some((p) => !ALL_PRODUCTS.includes(p))
    ? [{ unit: null, label: "Your own words", items: t.products.filter((p) => !ALL_PRODUCTS.includes(p)) }] : [])];
  const done = [t.products.length > 0, t.countries.length > 0, true, true];

  async function save(start: boolean, paused = false) {
    if (!ready || saving) return;
    setSaving(true);
    setError(null);
    try {
      const body: Task = {
        ...t, name: name.trim() || auto, units: units.length ? units : t.units, buyer_types: who.buyers, sources: src,
        fairs: f.fairs ? (t.fairs?.length ? t.fairs : ALL_FAIRS) : [], countries: t.countries.map((c) => c.toUpperCase()),
        languages: t.languages.map((l) => l.toLowerCase()), enabled: paused ? false : editing ? t.enabled : true,
      };
      const saved = editing ? await api.updateTask(t.id!, body) : await api.createTask(body);
      if (start && saved.id) await api.runTask(saved.id);
      onDone();
    } catch (e) {
      setError(errMsg(e));
      setSaving(false);
    }
  }

  return (
    <div className="ld-stack">
      <button type="button" className="ld-back" onClick={onDone}>← Search tasks</button>
      <div className="ld-page-head">
        <div><h1>{editing ? `Change “${t.name}”` : "Find new buyers"}</h1><p>{editing ? "Change the answers and save." : "Start from a ready-made search, or answer 4 questions."}</p></div>
        <ol className="ld-steps" aria-label="Progress">
          {["Products", "Countries", "Who", "How often"].map((label, i) => <li key={label} className={done[i] ? "done" : ""}><span>{done[i] ? "✓" : i + 1}</span>{label}</li>)}
        </ol>
      </div>
      <ErrorBox error={error} />
      <div className="ld-taskform">
        <form className="ld-stack" onSubmit={(e) => { e.preventDefault(); save(!editing); }}>
          {!editing && (
            <section className="ld-card" aria-labelledby="ld-tpl-h">
              <h2 id="ld-tpl-h" className="ld-cap">Ready-made searches</h2>
              <div className="ld-templates">
                {TEMPLATES.map((tp) => (
                  <button key={tp.label} type="button" className="ld-pick-card" onClick={() => fill(tp.set, tp.who, tp.fairs)}>
                    <span className="ld-name">{tp.label}</span><span className="ld-muted">{tp.hint}</span>
                  </button>
                ))}
              </div>
              <label className="ld-field">Or start from a trade fair
                <select value="" onChange={(e) => { const m = FAIR_MARKETS.find((x) => x.id === e.target.value); if (m) fill(fromFair(m), "bulk", false); }}>
                  <option value="">Pick a fair to fill in the countries around it…</option>
                  {FAIR_MARKETS.map((m) => <option key={m.id} value={m.id}>{m.label} ({m.when})</option>)}
                </select>
              </label>
              <p className="ld-muted">A fair finds importers, distributors and supermarket chains in the countries around it: the kind of buyers who visit. Fairs never publish their visitors, so the agent looks for these companies on the open web.</p>
            </section>
          )}

          <section className="ld-card">
            <h2 className="ld-q"><span className={done[0] ? "done" : ""}>1</span>What do you want to sell?</h2>
            <p className="ld-muted">Pick one or more. The factory unit is chosen for you.</p>
            {products.map((g) => (
              <div key={g.label} className="ld-group">
                <div className="ld-group-top"><span className="ld-cap">{g.label}</span>
                  {g.unit && <button type="button" className="ld-link" onClick={() => addAll("products", g.items)}>{g.items.every((p) => t.products.includes(p)) ? "Clear group" : "Pick all"}</button>}
                </div>
                <div className="ld-row" role="group" aria-label={g.label}>
                  {g.items.map((p) => <button key={p} type="button" aria-pressed={t.products.includes(p)} className={`ld-pill${t.products.includes(p) ? " on" : ""}`} onClick={() => flip("products", p)}>{nice(p)}</button>)}
                </div>
              </div>
            ))}
          </section>

          <section className="ld-card">
            <h2 className="ld-q"><span className={done[1] ? "done" : ""}>2</span>Which countries?</h2>
            <p className="ld-muted">Add a whole region with one click, or pick countries.</p>
            <div className="ld-row">{REGIONS.map((r) => <button key={r.label} type="button" className="ld-btn ld-btn-sm" onClick={() => addAll("countries", r.cs)}>+ {r.label}</button>)}</div>
            <div className="ld-row" role="group" aria-label="Countries">
              {countries.map((c) => <button key={c} type="button" aria-pressed={t.countries.includes(c)} className={`ld-pill${t.countries.includes(c) ? " on" : ""}`} onClick={() => flip("countries", c)}>{countryName(c)}</button>)}
              <label className="ld-sr" htmlFor="ld-more-country">Another country (2-letter code)</label>
              <input id="ld-more-country" className="ld-code" placeholder="Other: 2-letter code, e.g. EG" maxLength={2} value={extraCountry}
                onChange={(e) => setExtraCountry(e.target.value.toUpperCase().replace(/[^A-Z]/g, ""))}
                onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); if (extraCountry.length === 2 && !t.countries.includes(extraCountry)) set({ countries: [...t.countries, extraCountry] }); setExtraCountry(""); } }} />
            </div>
            <p className="ld-muted">{t.countries.length ? `${t.countries.length} ${t.countries.length === 1 ? "country" : "countries"} picked` : "No country picked yet"}</p>
          </section>

          <section className="ld-card">
            <h2 className="ld-q"><span className="done">3</span>Who should it find?</h2>
            <div className="ld-who" role="radiogroup" aria-label="Who to find">
              {(Object.keys(WHO) as Who[]).map((w) => (
                <button key={w} type="button" role="radio" aria-checked={f.who === w} className={`ld-pick-card${f.who === w ? " on" : ""}`} onClick={() => setF((x) => ({ ...x, who: w }))}>
                  <span className="ld-name">{WHO[w].label}</span><span className="ld-muted">{WHO[w].hint}</span>{WHO[w].tag && <span className="ld-tag ld-tag-gold">{WHO[w].tag}</span>}
                </button>
              ))}
            </div>
            {f.who === "now" && !t.feed_urls.length && <p className="ld-muted">Add a tender or buy-request feed under More options for the best results; without one the agent uses web search only.</p>}
          </section>

          <section className="ld-card">
            <h2 className="ld-q"><span className="done">4</span>How often, and how much?</h2>
            <div className="ld-row ld-gap-lg">
              <div><div className="ld-cap">Look for new buyers</div>
                <div className="ld-seg" role="radiogroup" aria-label="How often">
                  {[...OFTEN, ...(OFTEN.some((o) => o.m === t.schedule_minutes) ? [] : [{ m: t.schedule_minutes, label: `Every ${Math.round(t.schedule_minutes / 60)} h` }])].map((o) => (
                    <button key={o.m} type="button" role="radio" aria-checked={t.schedule_minutes === o.m} className={t.schedule_minutes === o.m ? "on" : ""} onClick={() => set({ schedule_minutes: o.m })}>{o.label}</button>
                  ))}
                </div></div>
              <div><div className="ld-cap">Companies checked each time</div>
                <div className="ld-seg" role="radiogroup" aria-label="Companies each time">
                  {[...SIZES, ...(SIZES.some((z) => z.n === t.max_companies_per_run) ? [] : [{ n: t.max_companies_per_run, label: `${t.max_companies_per_run}` }])].map((z) => (
                    <button key={z.n} type="button" role="radio" aria-checked={t.max_companies_per_run === z.n} className={t.max_companies_per_run === z.n ? "on" : ""} onClick={() => set({ max_companies_per_run: z.n })}>{z.label}</button>
                  ))}
                </div></div>
            </div>
            <label className="ld-check"><input type="checkbox" checked={f.fairs} onChange={(e) => setF((x) => ({ ...x, fairs: e.target.checked }))} /> Also check trade fair exhibitor lists (Anuga, ISM, SIAL Paris)</label>
          </section>

          <section className="ld-card">
            <button type="button" className="ld-more" aria-expanded={more} onClick={() => setMore((x) => !x)}>
              More options <span className="ld-muted">{more ? "Hide" : "Optional · good defaults are set"}</span>
            </button>
            {more && (
              <div className="ld-adv">
                <label>Search languages<ListInput key={`l${filled}`} value={t.languages} onChange={(v) => set({ languages: v })} placeholder="en, ar, fr" /></label>
                <label>Cities for map search (one per line)<ListInput key={`c${filled}`} multiline rows={3} value={t.locations} onChange={(v) => set({ locations: v })} placeholder={"Dubai, UAE\nJeddah, Saudi Arabia"} /></label>
                <label>Must mention<ListInput value={t.keywords} onChange={(v) => set({ keywords: v })} placeholder="e.g. private label" /></label>
                <label>Never include<ListInput value={t.exclude_keywords} onChange={(v) => set({ exclude_keywords: v })} placeholder="job, vacancy, recipe" /></label>
                <label>Send to review below score<input type="number" min={0} max={100} value={t.min_score} onChange={(e) => set({ min_score: Number(e.target.value) })} /></label>
                <label>Companies with no email or phone
                  <select value={t.keep_rule} onChange={(e) => set({ keep_rule: e.target.value as Task["keep_rule"] })}>
                    <option value="all">Keep them in Needs contact</option><option value="contact_only">Leave them out</option><option value="min_score">Keep only if the score is high</option>
                  </select>
                </label>
                {t.keep_rule === "min_score" && <label>Keep if score at least<input type="number" min={0} max={100} value={t.keep_min_score} onChange={(e) => set({ keep_min_score: Number(e.target.value) })} /></label>}
                <label>Extra list pages, one link per line (embassy lists, exhibitor PDFs)<ListInput multiline rows={2} value={t.directory_urls} onChange={(v) => set({ directory_urls: v })} placeholder="https://…" /></label>
                <label>Tender or buy-request feeds, one RSS link per line<ListInput multiline rows={2} value={t.feed_urls} onChange={(v) => set({ feed_urls: v })} placeholder="https://…/rss" /></label>
                <label>Your own product words (comma separated)<ListInput key={`p${filled}`} value={t.products} onChange={(v) => set({ products: lower(v) })} /></label>
                {editing && <label className="ld-check"><input type="checkbox" checked={t.enabled} onChange={(e) => set({ enabled: e.target.checked })} /> Running (untick to pause it)</label>}
              </div>
            )}
          </section>
        </form>

        <aside className="ld-summary" aria-label="Summary">
          <div className="ld-cap">What the agent will do</div>
          <p className="ld-summary-text">{ready ? `Find ${who.label.toLowerCase()} of ${list(t.products)} in ${short(names)}, ${often}.` : "Pick at least one product and one country."}</p>
          {ready && <ul>{src.map((s) => <li key={s}><span aria-hidden="true">✓</span>{SOURCE_WORDS[s]}</li>)}</ul>}
          {ready && <p className="ld-summary-note">Checks up to {t.max_companies_per_run} companies each time. New leads land in Active demand or Prospects, best first; weak ones go to the Review queue.</p>}
          <label className="ld-field">Task name<input value={name} onChange={(e) => setF((x) => ({ ...x, name: e.target.value }))} /></label>
          {editing ? (
            <button type="button" className="ld-btn ld-btn-gold ld-btn-big" disabled={!ready || saving} onClick={() => save(false)}>{saving ? "Saving…" : "Save changes"}</button>
          ) : (
            <>
              <button type="button" className="ld-btn ld-btn-gold ld-btn-big" disabled={!ready || saving} onClick={() => save(true)}>{saving ? "Saving…" : "Start searching"}</button>
              <button type="button" className="ld-btn ld-btn-ghost" disabled={!ready || saving} onClick={() => save(false, true)}>Save paused</button>
            </>
          )}
          {ready && !editing && <p className="ld-summary-note">The first search starts as soon as you save. Pause or change it any time.</p>}
        </aside>
      </div>
    </div>
  );
}

// ---------- Run log ----------

const DROP_LABELS: Record<string, string> = {
  already_checked: "already checked in the last 30 days", next_run: "left for the next run", duplicate: "found twice",
  same_company: "same company (e.g. another store of a chain)", blocked: "on the block list", junk_site: "not a company site",
  site_unreadable: "website could not be read", product_not_found: "product not mentioned on their site",
  competitor: "manufacturer (competitor)", excluded_keyword: "excluded word", error: "error",
};
const SENT_LABELS: Record<string, string> = {
  added: "new in the lists", review: "new, in the Review queue", merged: "already in Leads (merged)", seen: "already sent",
  suppressed: "opted out", blocked: "on the block list", skipped: "not kept (task's keep rule)", waiting: "waiting to be sent",
  error: "could not be saved",
};
const counts = (m: Record<string, number> | undefined, labels: Record<string, string>) =>
  Object.entries(m ?? {}).filter(([, n]) => n > 0).map(([k, n]) => `${n} ${labels[k] ?? k.replace(/_/g, " ")}`).join(" · ");

/** Why a run gave the leads it did: notes from the source, what was sent, what was dropped and why. */
export function RunDetails({ run }: { run: Run }) {
  const d = run.details;
  if (!d) return null;
  const sent = counts(d.sent, SENT_LABELS);
  const dropped = counts(d.dropped, DROP_LABELS);
  return (
    <div className="ld-run-why">
      {d.notes?.map((n, i) => <p key={i} className="ld-muted">{n}</p>)}
      {sent && <p><b>Sent:</b> {sent}</p>}
      {dropped && <p><b>Dropped:</b> {dropped}</p>}
    </div>
  );
}

function Runs({ id }: { id: number }) {
  const [runs, setRuns] = useState<Run[] | null>(null);
  useEffect(() => { api.runs(id).then(setRuns).catch(() => setRuns([])); }, [id]);
  if (!runs) return <p className="ld-muted">Loading…</p>;
  if (!runs.length) return <p className="ld-muted">No runs yet.</p>;
  return (
    <div className="ld-table-wrap ld-boxed">
      <table className="ld-table">
        <thead><tr><th scope="col">When</th><th scope="col">Source</th><th scope="col">Found</th><th scope="col">New</th><th scope="col">Result and why</th></tr></thead>
        <tbody>{runs.slice(0, 15).map((r) => (
          <tr key={r.id}><td className="ld-nowrap">{fmtDate(r.started_at)}</td><td>{r.source}</td><td>{r.found}</td><td>{r.new_leads}</td>
            <td><span className={`ld-tag ${r.status === "failed" ? "ld-tag-red" : r.status === "done" ? "ld-tag-green" : "ld-tag-grey"}`}>{r.status}{r.error ? `: ${r.error}` : ""}</span><RunDetails run={r} /></td></tr>
        ))}</tbody>
      </table>
    </div>
  );
}

// ---------- The list ----------

const SOURCE_SHORT: Record<string, string> = {
  osm: "map", wikidata: "company lists", web_search: "web search", directory_pages: "list pages", news_feeds: "news and buy-request feeds", trade_fairs: "trade fairs",
};

export function Tasks({ top, title, sub, tabs }: { top?: ReactNode; title: string; sub: string; tabs?: ReactNode }) {
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [editing, setEditing] = useState<Task | null>(null);
  const [formKey, setFormKey] = useState(0);
  const [open, setOpen] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sure, setSure] = useState<number | null>(null); // Delete asks once
  const load = () => api.tasks().then(setTasks).catch((e) => setError(errMsg(e)));
  useEffect(() => { load(); }, []);
  const startEdit = (t: Task) => { setEditing(t); setFormKey((k) => k + 1); };
  const act = (fn: () => Promise<unknown>) => fn().then(load).catch((e) => setError(errMsg(e)));
  const manage = access().manage;

  if (editing) return <TaskForm key={formKey} initial={editing} onDone={() => { setEditing(null); load(); }} />;

  return (
    <section className="ld-stack">
      <Head title={title} sub={sub}>
        {top}
        {manage && <button type="button" className="ld-btn ld-btn-gold" onClick={() => startEdit({ ...EMPTY })}>New task</button>}
      </Head>
      {tabs}
      <ErrorBox error={error} />
      {tasks && !tasks.length && <Empty>No search tasks yet. {manage ? "Press New task, for example “Wafer importers in the Gulf”." : "A manager sets them up."}</Empty>}
      {tasks?.map((t) => (
        <article key={t.id} className="ld-card">
          <div className="ld-card-top">
            <div>
              <div className="ld-name">{t.name} {!t.enabled && <span className="ld-tag ld-tag-grey">Paused</span>}</div>
              <div className="ld-muted">
                {t.products.join(", ") || "any product"} · {t.countries.join(", ") || "any country"} · {t.sources.map((s) => SOURCE_SHORT[s] ?? s).join(", ")}
                {t.sources.includes("trade_fairs") && t.fairs?.length ? ` (${t.fairs.map((x) => x.toUpperCase()).join(", ")})` : ""} · every {Math.round(t.schedule_minutes / 60)} h
              </div>
              <div className="ld-muted">Last run {fmtDate(t.last_run_at)} · next {t.enabled ? fmtDate(t.next_run_at) : "—"}</div>
            </div>
            <div className="ld-row">
              {manage && <button type="button" className="ld-btn" onClick={() => act(() => api.runTask(t.id!))}>Run now</button>}
              {manage && <button type="button" className="ld-btn" onClick={() => startEdit(t)}>Edit</button>}
              <button type="button" className="ld-btn" aria-expanded={open === t.id} onClick={() => setOpen(open === t.id ? null : t.id!)}>{open === t.id ? "Hide runs" : "Runs"}</button>
              {manage && (sure === t.id
                ? <><button type="button" className="ld-btn ld-danger" onClick={() => { setSure(null); act(() => api.deleteTask(t.id!)); }}>Yes, delete</button>
                  <button type="button" className="ld-btn" onClick={() => setSure(null)}>Keep</button></>
                : <button type="button" className="ld-btn ld-danger" onClick={() => setSure(t.id!)}>Delete</button>)}
            </div>
          </div>
          {open === t.id && <Runs id={t.id!} />}
        </article>
      ))}
    </section>
  );
}
