"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { cx } from "./ui";
import type { Toast } from "./MailApp";

type Row = {
  email: string; name: string; connected: boolean; sent_today: number; daily_limit: number; queued: number;
  replies_today: number; enabled: boolean; admin: boolean; pin_set: boolean;
};

export default function TeamTab({ toast }: { toast: Toast }) {
  const [rows, setRows] = useState<Row[] | null>(null);
  const load = useCallback(() => api.get<Row[]>("/admin/team").then(setRows).catch(() => setRows([])), []);
  useEffect(() => {
    load();
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
  }, [load]);

  async function setAccess(r: Row, enabled: boolean) {
    try {
      await api.post("/admin/team/access", { email: r.email, enabled });
      toast("ok", `Mailing turned ${enabled ? "on" : "off"} for ${r.email}.`);
    } catch (e) {
      toast("bad", (e as Error).message);
    }
    load();
  }
  if (!rows) return <div className={cx("pane")}><p className={cx("small")}>Loading…</p></div>;
  return (
    <div className={cx("pane")}>
      <div className={cx("tbl")}>
        <table>
          <thead><tr><th>Staff</th><th>Mailbox</th><th className={cx("num")}>Sent today</th><th className={cx("num")}>Limit</th><th className={cx("num")}>Waiting</th><th className={cx("num")}>Replies today</th><th>Mailing</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.email}>
                <td>{r.name}<div className={cx("small")}>{r.email}</div></td>
                <td>{r.connected ? <span className={cx("tag t-ok")}>Connected</span> : <span className={cx("tag t-bad")}>Not connected</span>}</td>
                <td className={cx("num")}>{r.sent_today}</td><td className={cx("num")}>{r.daily_limit}</td>
                <td className={cx("num")}>{r.queued}</td><td className={cx("num")}>{r.replies_today}</td>
                <td>
                  {r.admin ? <span className={cx("tag t-ok")}>Admin</span> : r.enabled ? (
                    <><span className={cx("tag t-ok")}>On</span>{" "}
                      <button className={cx("btn link danger")} type="button" onClick={() => setAccess(r, false)}>Turn off</button></>
                  ) : (
                    <><span className={cx("tag t-bad")}>Off</span>{" "}
                      <button className={cx("btn link")} type="button" onClick={() => setAccess(r, true)}>Turn on</button></>
                  )}
                  {!r.pin_set && <div className={cx("small")}>No PIN yet</div>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
