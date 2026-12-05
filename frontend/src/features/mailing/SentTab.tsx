"use client";

import { useCallback, useEffect, useState } from "react";
import { api, when, type CampaignRow, type MessageRow } from "./api";
import { cx } from "./ui";
import type { Toast } from "./MailApp";

const STATUS: Record<string, [string, string]> = {
  queued: ["t-muted", "Waiting"], sent: ["t-ok", "Sent"], failed: ["t-bad", "Failed"], bounced: ["t-bad", "Bounced"],
  skipped: ["t-warn", "Skipped"], cancelled: ["t-muted", "Cancelled"],
};
const FILTERS = [["", "All"], ["sent", "Sent"], ["opened", "Opened"], ["clicked", "Clicked"], ["replied", "Replied"],
  ["bounced", "Bounced"], ["failed", "Failed"], ["queued", "Waiting"], ["skipped", "Skipped"]];

function pct(n: number, of: number) {
  return of ? ` (${Math.round((n / of) * 100)}%)` : "";
}

function Detail({ id, toast }: { id: number; toast: Toast }) {
  const [filter, setFilter] = useState("");
  const [page, setPage] = useState(0);
  const [data, setData] = useState<{ total: number; items: MessageRow[] } | null>(null);
  useEffect(() => {
    api.get<{ total: number; items: MessageRow[] }>(`/campaigns/${id}/messages?status=${filter}&offset=${page * 100}&limit=100`)
      .then(setData).catch((e) => toast("bad", e.message));
  }, [id, filter, page, toast]);
  return (
    <div className={cx("pane")} style={{ padding: "10px 0 0" }}>
      <div className={cx("flex")}>
        {FILTERS.map(([k, label]) => (
          <button key={k} type="button" className={cx("pill")} aria-pressed={filter === k} onClick={() => { setFilter(k); setPage(0); }}>{label}</button>
        ))}
      </div>
      {!data ? <p className={cx("small")}>Loading…</p> : data.items.length === 0 ? <div className={cx("empty")}>None here.</div> : (
        <div className={cx("tbl")}>
          <table>
            <thead><tr><th>Customer</th><th>Company</th><th>Status</th><th>Sent</th><th>Opened</th><th>Clicked</th><th>Replied</th></tr></thead>
            <tbody>
              {data.items.map((m) => {
                const [cls, label] = STATUS[m.status] ?? ["t-muted", m.status];
                return (
                  <tr key={m.id}>
                    <td>{m.to_name || m.to_email}<div className={cx("small")}>{m.to_email}</div></td>
                    <td>{m.company}</td>
                    <td><span className={cx("tag", cls)}>{label}</span>
                      {m.unsubscribed_at && <> <span className={cx("tag t-warn")}>Unsubscribed</span></>}
                      {m.error && <div className={cx("small")}>{m.error}</div>}</td>
                    <td className={cx("small")}>{when(m.sent_at)}</td>
                    <td className={cx("small")}>{m.opened_at ? `${when(m.opened_at)}${m.open_count > 1 ? ` · ${m.open_count}×` : ""}` : ""}</td>
                    <td className={cx("small")}>{m.clicked_at ? `${when(m.clicked_at)}${m.click_count > 1 ? ` · ${m.click_count}×` : ""}` : ""}</td>
                    <td className={cx("small")}>{when(m.replied_at)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {data && data.total > 100 && (
        <div className={cx("flex")}>
          <button className={cx("btn")} type="button" disabled={page === 0} onClick={() => setPage(page - 1)}>← Previous</button>
          <span className={cx("small")}>Page {page + 1} of {Math.ceil(data.total / 100)}</span>
          <button className={cx("btn")} type="button" disabled={(page + 1) * 100 >= data.total} onClick={() => setPage(page + 1)}>Next →</button>
        </div>
      )}
    </div>
  );
}

export default function SentTab({ toast, onChange }: { toast: Toast; onChange: () => void }) {
  const [rows, setRows] = useState<CampaignRow[] | null>(null);
  const [open, setOpen] = useState<number | null>(null);

  const load = useCallback(() => {
    api.get<CampaignRow[]>("/campaigns").then(setRows).catch((e) => toast("bad", e.message));
  }, [toast]);
  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load]);

  async function cancel(id: number) {
    try {
      const r = await api.post<{ cancelled: number }>(`/campaigns/${id}/cancel`);
      toast("ok", `Stopped. ${r.cancelled} emails that hadn't gone yet won't be sent.`);
      load();
      onChange();
    } catch (e) {
      toast("bad", (e as Error).message);
    }
  }

  if (!rows) return <div className={cx("pane")}><p className={cx("small")}>Loading…</p></div>;
  if (!rows.length) return <div className={cx("pane")}><div className={cx("empty")}>Nothing sent yet. Emails you send show up here with their numbers.</div></div>;

  return (
    <div className={cx("pane")}>
      <p className={cx("small")} style={{ margin: 0 }}>
        <b>Opened</b> is a rough number: some email apps load pictures by themselves, others block them.
        Clicks, replies, bounces and unsubscribes are exact. Updates every 15 seconds.
      </p>
      {rows.map((c) => (
        <div key={c.id} className={cx("tbl")} style={{ padding: 12 }}>
          <div className={cx("flex")} style={{ justifyContent: "space-between" }}>
            <div>
              <b>{c.subject}</b>
              <div className={cx("small")}>{when(c.created_at)} · {c.language} · {c.total} customers{c.cancelled ? " · stopped" : ""}</div>
            </div>
            <div className={cx("flex")}>
              {c.queued > 0 && !c.cancelled && <button className={cx("btn")} type="button" onClick={() => cancel(c.id)}>Stop sending</button>}
              <button className={cx("btn")} type="button" onClick={() => setOpen(open === c.id ? null : c.id)}>{open === c.id ? "Hide" : "Details"}</button>
            </div>
          </div>
          <div className={cx("stats")} style={{ marginTop: 8 }}>
            <span className={cx("tag t-ok")}>Sent {c.sent}</span>
            {c.queued > 0 && <span className={cx("tag t-muted")}>Waiting {c.queued}</span>}
            <span className={cx("tag t-muted")}>Opened {c.opened}{pct(c.opened, c.sent)}</span>
            <span className={cx("tag t-muted")}>Clicked {c.clicked}{pct(c.clicked, c.sent)}</span>
            <span className={cx("tag t-ok")}>Replied {c.replied}{pct(c.replied, c.sent)}</span>
            {c.bounced > 0 && <span className={cx("tag t-bad")}>Bounced {c.bounced}</span>}
            {c.failed > 0 && <span className={cx("tag t-bad")}>Failed {c.failed}</span>}
            {c.skipped > 0 && <span className={cx("tag t-warn")}>Skipped {c.skipped}</span>}
            {c.unsubscribed > 0 && <span className={cx("tag t-warn")}>Unsubscribed {c.unsubscribed}</span>}
          </div>
          {open === c.id && <Detail id={c.id} toast={toast} />}
        </div>
      ))}
    </div>
  );
}
