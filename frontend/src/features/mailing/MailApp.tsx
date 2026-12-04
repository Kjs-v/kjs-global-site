"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, connectUrl, SIGNED_OUT_EVENT, type Me, type Selection } from "./api";
import { bodyFont, headFont } from "./fonts";
import { cx, Icon, useMode } from "./ui";
import ConnectBox from "./ConnectBox";
import WriteTab from "./WriteTab";
import CustomersTab from "./CustomersTab";
import SentTab from "./SentTab";
import RepliesTab from "./RepliesTab";
import TeamTab from "./TeamTab";

export type Toast = (kind: "ok" | "bad" | "warn", msg: string) => void;
type TabKey = "write" | "cust" | "sent" | "replies" | "team";

/**
 * The whole Mailing app. `fullPage` fills the browser window (this app on its own, port 3100);
 * leave it off inside the portal, where the portal's page gives the space.
 */
export default function MailApp({ fullPage = false }: { fullPage?: boolean }) {
  const [mode, setMode] = useMode();
  const [me, setMe] = useState<Me | null>(null);
  const [signedOut, setSignedOut] = useState(false);
  const [tab, setTab] = useState<TabKey>("write");
  const [toast, setToastState] = useState<{ kind: string; msg: string } | null>(null);
  const [selection, setSelection] = useState<Selection>({ excludeCompanies: [], excludeIds: [] });
  const [custVersion, setCustVersion] = useState(0); // bump when customers change
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const showToast: Toast = useCallback((kind, msg) => {
    setToastState({ kind, msg });
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setToastState(null), 7000);
  }, []);

  const loadMe = useCallback(async () => {
    try {
      setMe(await api.get<Me>("/me"));
    } catch {
      /* 401 shows the Connect box */
    }
  }, []);

  useEffect(() => {
    const out = () => { setSignedOut(true); setMe(null); };
    window.addEventListener(SIGNED_OUT_EVENT, out);
    return () => window.removeEventListener(SIGNED_OUT_EVENT, out);
  }, []);

  useEffect(() => {
    if (signedOut) return;
    const tick = () => { api.get<Me>("/me").then(setMe).catch(() => null); };
    tick();
    const t = setInterval(tick, 20000);
    return () => clearInterval(t);
  }, [signedOut]);

  const customersChanged = useCallback(() => {
    setCustVersion((v) => v + 1);
    loadMe();
  }, [loadMe]);

  const rootClass = `${cx("root", fullPage && "page")} ${bodyFont.variable} ${headFont.variable}`;
  const dark = mode === "dark";
  const themeButton = (
    <button className={cx("iconBtn")} type="button" onClick={() => setMode(dark ? "light" : "dark")}
            aria-label={dark ? "Light theme" : "Dark theme"} title={dark ? "Light theme" : "Dark theme"}>
      <Icon name={dark ? "sun" : "moon"} />
    </button>
  );

  if (signedOut) {
    return <div className={rootClass} data-mode={mode}><ConnectBox themeButton={themeButton} /></div>;
  }
  if (!me) {
    return (
      <div className={rootClass} data-mode={mode}>
        <div className={cx("win")}><div className={cx("pane")}><p className={cx("small")}>Loading…</p></div></div>
      </div>
    );
  }

  const pct = Math.min(100, (me.sent_today / Math.max(1, me.daily_limit)) * 100);
  const tabs: [TabKey, string, number?][] = [
    ["write", "Write email"],
    ["cust", `Customers (${me.customers})`],
    ["sent", me.queued ? `Sent · ${me.queued} waiting` : "Sent"],
    ["replies", "Replies", me.unread_replies],
  ];
  if (me.admin) tabs.push(["team", "Team"]);

  async function logout() {
    await api.post("/auth/logout").catch(() => null);
    setSignedOut(true);
    setMe(null);
  }

  return (
    <div className={rootClass} data-mode={mode}>
      <div className={cx("win")}>
        <div className={cx("tbar")}>
          <div className={cx("ttl")}>
            <span className={cx("appic")}><Icon name="mail" /></span>
            <div><b>Mailing</b><span>Send from your own @kjsindia.com address</span></div>
          </div>
          <div className={cx("meter")} title="Emails you sent today (Cc and Bcc copies count too)">
            <span className={cx("lb")}>Today</span>
            <span className={cx("track")}><i style={{ width: `${pct}%` }} /></span>
            <span><b>{me.sent_today}</b> / {me.daily_limit}</span>
          </div>
          {me.connected ? (
            <span className={cx("who")}>
              {/* eslint-disable-next-line @next/next/no-img-element -- a small Google profile picture */}
              {me.picture ? <img src={me.picture} alt="" referrerPolicy="no-referrer" /> : null}
              <span className={cx("dot")} />
              {me.email}
            </span>
          ) : (
            <a className={cx("btn primary")} href={connectUrl(me.email)}>Connect with mail</a>
          )}
          <div className={cx("wctl")}>
            {themeButton}
            <button className={cx("iconBtn")} type="button" onClick={logout} aria-label="Sign out" title="Sign out">
              <Icon name="logout" />
            </button>
          </div>
        </div>

        {!me.connected && (
          <div className={cx("toast warn")}>
            {me.notice || "Your mailbox isn't connected."}{" "}
            <a className={cx("btn link")} href={connectUrl(me.email)}>Connect with mail</a>
          </div>
        )}
        {me.connected && me.notice && <div className={cx("toast warn")}>{me.notice}</div>}

        <div className={cx("tabs")} role="tablist">
          {tabs.map(([key, label, badge]) => (
            <button key={key} className={cx("tab")} role="tab" aria-selected={tab === key} type="button" onClick={() => setTab(key)}>
              {label}{badge ? <span className={cx("badge")}>{badge}</span> : null}
            </button>
          ))}
        </div>

        {toast && <div className={cx("toast", toast.kind)} role="status">{toast.msg}</div>}

        <div hidden={tab !== "write"}>
          <WriteTab me={me} selection={selection} setSelection={setSelection} custVersion={custVersion}
                    toast={showToast} goCustomers={() => setTab("cust")} onSent={() => { loadMe(); setTab("sent"); }} />
        </div>
        {tab === "cust" && <CustomersTab me={me} selection={selection} setSelection={setSelection}
                                         toast={showToast} onChange={customersChanged} custVersion={custVersion} />}
        {tab === "sent" && <SentTab toast={showToast} onChange={loadMe} />}
        {tab === "replies" && <RepliesTab toast={showToast} onChange={loadMe} />}
        {tab === "team" && me.admin && <TeamTab />}

        <div className={cx("sbar")}>
          <span>{me.connected ? `Connected as ${me.email} · emails go from your own address` : "Mailbox not connected"}</span>
          <span>Emails go one by one, in small batches. Customers never see each other.</span>
        </div>
      </div>
    </div>
  );
}
