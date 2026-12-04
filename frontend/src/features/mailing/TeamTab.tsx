"use client";

import { useEffect, useState } from "react";
import { api } from "./api";
import { cx } from "./ui";

type Row = { email: string; name: string; connected: boolean; sent_today: number; daily_limit: number; queued: number; replies_today: number };

export default function TeamTab() {
  const [rows, setRows] = useState<Row[] | null>(null);
  useEffect(() => {
    const load = () => api.get<Row[]>("/admin/team").then(setRows).catch(() => setRows([]));
    load();
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
  }, []);
  if (!rows) return <div className={cx("pane")}><p className={cx("small")}>Loading…</p></div>;
  return (
    <div className={cx("pane")}>
      <div className={cx("tbl")}>
        <table>
          <thead><tr><th>Staff</th><th>Mailbox</th><th className={cx("num")}>Sent today</th><th className={cx("num")}>Limit</th><th className={cx("num")}>Waiting</th><th className={cx("num")}>Replies today</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.email}>
                <td>{r.name}<div className={cx("small")}>{r.email}</div></td>
                <td>{r.connected ? <span className={cx("tag t-ok")}>Connected</span> : <span className={cx("tag t-bad")}>Not connected</span>}</td>
                <td className={cx("num")}>{r.sent_today}</td><td className={cx("num")}>{r.daily_limit}</td>
                <td className={cx("num")}>{r.queued}</td><td className={cx("num")}>{r.replies_today}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
