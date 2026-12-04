"use client";

import { useCallback, useEffect, useState } from "react";
import { api, when, type ReplyRow } from "./api";
import { cx } from "./ui";
import type { Toast } from "./MailApp";

export default function RepliesTab({ toast, onChange }: { toast: Toast; onChange: () => void }) {
  const [bounces, setBounces] = useState(false);
  const [rows, setRows] = useState<ReplyRow[] | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);

  const load = useCallback(() => {
    api.get<{ items: ReplyRow[] }>(`/replies?bounces=${bounces}`).then((r) => setRows(r.items)).catch((e) => toast("bad", e.message));
  }, [bounces, toast]);
  useEffect(() => {
    load();
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
  }, [load]);

  async function toggle(r: ReplyRow) {
    setOpen(open === r.id ? null : r.id);
    setText("");
    if (!r.read) {
      await api.post(`/replies/${r.id}/read`).catch(() => null);
      setRows((cur) => cur?.map((x) => (x.id === r.id ? { ...x, read: true } : x)) ?? null);
      onChange();
    }
  }

  async function answer(r: ReplyRow) {
    if (!text.trim()) { toast("warn", "Write something first."); return; }
    setSending(true);
    try {
      await api.post(`/replies/${r.id}/answer`, { text });
      toast("ok", `✓ Reply sent to ${r.from_name || r.from_email}.`);
      setRows((cur) => cur?.map((x) => (x.id === r.id ? { ...x, answered: true } : x)) ?? null);
      setText("");
    } catch (e) {
      toast("bad", (e as Error).message);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className={cx("pane")}>
      <div className={cx("info")}>
        Customer replies show up in <b>two places</b>: here, and in your normal Gmail inbox (laptop and phone).
        New replies are checked every 2 minutes.
      </div>
      <div className={cx("flex")}>
        <button type="button" className={cx("pill")} aria-pressed={!bounces} onClick={() => setBounces(false)}>Replies</button>
        <button type="button" className={cx("pill")} aria-pressed={bounces} onClick={() => setBounces(true)}>Bounced (wrong addresses)</button>
      </div>
      {!rows ? <p className={cx("small")}>Loading…</p> : rows.length === 0 ? (
        <div className={cx("empty")}>{bounces ? "No bounces. Every address worked so far." : "No replies yet."}</div>
      ) : (
        <div>
          {rows.map((r) => (
            <div key={r.id} className={cx("reply")} style={{ marginBottom: 8 }}>
              <button type="button" className={cx("replyHead", !r.read && "unread")} onClick={() => toggle(r)}>
                <span>{r.from_name || r.from_email}<br /><span className={cx("small")}>{r.company || r.from_email}</span></span>
                <span className={cx("ellipsis")}>{r.subject}{r.answered && <> <span className={cx("tag t-ok")}>✓ You replied</span></>}</span>
                <span className={cx("small")}>{when(r.received_at)}</span>
              </button>
              {open === r.id && (
                <>
                  <div className={cx("replyBody")}>{bounces && <p><b>Failed address:</b> {r.to_email}</p>}{r.body_text}</div>
                  {!bounces && (
                    <div className={cx("replyBox")}>
                      <textarea aria-label="Your reply" value={text} onChange={(e) => setText(e.target.value)}
                                placeholder={`Write your reply to ${r.from_name || r.from_email}…`} />
                      <div className={cx("flex")}>
                        <button className={cx("btn primary")} type="button" disabled={sending} onClick={() => answer(r)}>{sending ? "Sending…" : "Send reply"}</button>
                        <span className={cx("small")}>Goes from your own address, in the same conversation, like replying in Gmail.</span>
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
