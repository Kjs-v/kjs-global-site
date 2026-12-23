'use client';
import { useEffect, useState, type ReactNode } from "react";
import { api } from "./api";
import { Head } from "./head";
import { CATEGORY_LABEL, ErrorBox, STATUS_LABEL, errMsg } from "./ui";
import { VIEWS } from "./views";

type Report = {
  total: number; verified_contact_rate: number | null; good_rate: number | null;
  by_category: Record<string, number>; by_status: Record<string, number>; by_country: Record<string, number>; by_source: Record<string, number>;
};

function Bars({ title, data, label }: { title: string; data: Record<string, number>; label?: (k: string) => string }) {
  const rows = Object.entries(data).sort((a, b) => b[1] - a[1]).slice(0, 12);
  const max = Math.max(1, ...rows.map((r) => r[1]));
  return (
    <section className="ld-card">
      <h2 className="ld-h2">{title}</h2>
      {!rows.length && <p className="ld-muted">No data yet.</p>}
      {rows.map(([k, v]) => (
        <div key={k} className="ld-bar-row">
          <span className="ld-bar-label">{label ? label(k) : k}</span>
          <span className="ld-bar"><span style={{ width: `${(v / max) * 100}%` }} /></span>
          <span className="ld-bar-value">{v}</span>
        </div>
      ))}
    </section>
  );
}

const pct = (x: number | null) => (x === null ? "—" : `${Math.round(x * 100)}%`);

export function Reports({ top }: { top?: ReactNode }) {
  const [days, setDays] = useState(30);
  const [r, setR] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let current = true; // ignore the answer if the range changed meanwhile
    setError(null);
    api.reports(days).then((x) => current && setR(x as Report)).catch((e) => current && setError(errMsg(e)));
    return () => { current = false; };
  }, [days]);

  return (
    <section className="ld-stack">
      <Head title={VIEWS.reports.title} sub={VIEWS.reports.sub}>
        {top}
        <label className="ld-field ld-inline">Period
          <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
            <option value={7}>Last 7 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option><option value={365}>Last year</option>
          </select>
        </label>
      </Head>
      <ErrorBox error={error} />
      {r && (
        <>
          <div className="ld-stats">
            <div className="ld-card ld-stat"><span>{r.total}</span>New leads</div>
            <div className="ld-card ld-stat"><span>{pct(r.verified_contact_rate)}</span>With a verified or likely contact</div>
            <div className="ld-card ld-stat"><span>{pct(r.good_rate)}</span>Marked good by sales</div>
          </div>
          <div className="ld-grid2">
            <Bars title="By list" data={r.by_category} label={(k) => CATEGORY_LABEL[k]?.replace(/^\S+\s/, "") || k} />
            <Bars title="By source" data={r.by_source} label={(k) => k.replace(/_/g, " ")} />
            <Bars title="By country" data={r.by_country} />
            <Bars title="By sales status" data={r.by_status} label={(k) => STATUS_LABEL[k] || k} />
          </div>
        </>
      )}
    </section>
  );
}
