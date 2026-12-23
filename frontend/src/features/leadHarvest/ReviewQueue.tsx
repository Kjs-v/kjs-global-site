'use client';
// Review queue (design board): one card per lead the agent was unsure of, a possible duplicate or a low score.
// Approve moves it into its list, Reject deletes it, Merge keeps one company with the contacts of both. Only
// harvest.manage decides; everyone with harvest.view can look and open the lead.
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { access } from "./access";
import { api } from "./api";
import { Head } from "./head";
import type { Company } from "./types";
import { CATEGORY_LABEL, Empty, ErrorBox, ScoreChip, errMsg } from "./ui";

export function ReviewQueue({ onOpen, refreshKey, onChanged, top, title, sub, tabs }: {
  onOpen: (id: number) => void; refreshKey: number; onChanged: () => void; top?: ReactNode; title: string; sub: string; tabs?: ReactNode;
}) {
  const [items, setItems] = useState<Company[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null);

  const load = useCallback(() => api.leads({ in_review: true, sort: "score", limit: 50 })
    .then((r) => { setItems(r.items); setTotal(r.total); setError(null); })
    .catch((e) => setError(errMsg(e))), []);
  useEffect(() => { load(); }, [load, refreshKey]);

  const act = async (id: number, fn: () => Promise<unknown>) => {
    setBusy(id);
    try {
      await fn();
      onChanged();
      await load();
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(null);
    }
  };
  const names = new Map((items ?? []).map((c) => [c.id, c.name]));

  return (
    <section className="ld-stack">
      <Head title={title} sub={sub}>{top}</Head>
      {tabs}
      <ErrorBox error={error} />
      {items && items.length === 0 && <Empty>Nothing to review. The agent sends low-score leads and possible duplicates here.</Empty>}
      {items?.map((c) => {
        const dup = c.possible_duplicate_of;
        const dupName = dup ? names.get(dup) ?? `lead #${dup}` : "";
        return (
          <article key={c.id} className="ld-card ld-review">
            <div className="ld-review-top">
              <ScoreChip score={c.score} />
              <div className="ld-grow">
                <div className="ld-name">{c.name}</div>
                <div className="ld-muted">{CATEGORY_LABEL[c.category]?.replace(/^\S+\s/, "")} · {c.buyer_type?.replace(/_/g, " ") || "type unknown"} · {[c.city, c.country].filter(Boolean).join(", ") || "place unknown"}</div>
              </div>
              <span className={`ld-tag ${dup ? "ld-tag-warn" : "ld-tag-grey"}`}>{dup ? "Possible duplicate" : "Low score"}</span>
            </div>
            <div className="ld-review-why">
              {dup
                ? <>Possible duplicate of <button type="button" className="ld-link" onClick={() => onOpen(dup)}>{dupName}</button>.</>
                : <>Score below the task&apos;s threshold. Reasons: {c.score_reasons.join(" · ") || "none given"}.</>}
            </div>
            <div className="ld-row">
              {access().manage && <>
                <button type="button" className="ld-btn ld-btn-gold" disabled={busy === c.id} onClick={() => act(c.id, () => api.review(c.id, true))}>Approve</button>
                {dup && <button type="button" className="ld-btn" disabled={busy === c.id} onClick={() => act(c.id, () => api.merge(c.id, dup))}>Merge into {dupName}</button>}
                <button type="button" className="ld-btn" disabled={busy === c.id} onClick={() => act(c.id, () => api.review(c.id, false))}>Reject</button>
              </>}
              <button type="button" className="ld-link" onClick={() => onOpen(c.id)}>Open lead</button>
            </div>
          </article>
        );
      })}
      {items && total > items.length && <p className="ld-muted">Showing the best {items.length} of {total}. Decide these and the next ones appear.</p>}
      <p className="ld-muted">Approve moves the lead into its list. Reject deletes it. Merge keeps one company with the contacts of both.</p>
    </section>
  );
}
