"use client";

import { useState } from "react";
import { type CompanyCount, type Selection } from "./api";
import { cx, Icon } from "./ui";
import { SHOW_COMPANIES } from "./compose";

/** Who gets it: the To row (companies chosen, "Choose customers") and the optional Cc and Bcc rows. */
export default function RecipientRows({ picked, recipients, removeCompany, goCustomers, selection, setSelection, cc, setCc, bcc, setBcc }: {
  picked: CompanyCount[]; recipients: number; removeCompany: (name: string) => void; goCustomers: () => void;
  selection: Selection; setSelection: (s: Selection) => void;
  cc: string | null; setCc: (v: string | null) => void; bcc: string | null; setBcc: (v: string | null) => void;
}) {
  const [showAllCo, setShowAllCo] = useState(false);
  const shown = showAllCo ? picked : picked.slice(0, SHOW_COMPANIES);

  return (
    <>
      <div className={cx("row")}>
        <span className={cx("lbl")}>To</span>
        <div className={cx("flex")}>
          <span className={cx("flex")} style={{ gap: 6 }}>
            {!recipients && <b>No customers chosen</b>}
            {recipients > 0 && shown.map((c) => (
              <span key={c.company} className={cx("chip co")} title={`${c.count} customer${c.count > 1 ? "s" : ""}`}>
                <Icon name="building" />{c.company || "No company"}{c.count > 1 && <span className={cx("small")}>({c.count})</span>}
                <button type="button" aria-label={`Don't send to ${c.company}`} title={`Don't send to ${c.company}`}
                        onClick={() => removeCompany(c.company)}>×</button>
              </span>
            ))}
            {recipients > 0 && picked.length > SHOW_COMPANIES && (
              <button className={cx("btn link")} type="button" onClick={() => setShowAllCo(!showAllCo)}>
                {showAllCo ? "show less" : `+${picked.length - SHOW_COMPANIES} more`}
              </button>
            )}
            {recipients > 0 && <span className={cx("small")}>{recipients} customer{recipients > 1 ? "s" : ""}</span>}
          </span>
          <button className={cx("btn")} type="button" onClick={goCustomers}>Choose customers</button>
          {selection.excludeCompanies.length + selection.excludeIds.length > 0 && (
            <button className={cx("btn link")} type="button" onClick={() => setSelection({ excludeCompanies: [], excludeIds: [] })}>
              Send to all again
            </button>
          )}
          <span className={cx("flex")} style={{ marginLeft: "auto", gap: 14 }}>
            {cc === null && <button className={cx("btn link")} type="button" onClick={() => setCc("")}>Cc</button>}
            {bcc === null && <button className={cx("btn link")} type="button" onClick={() => setBcc("")}>Bcc</button>}
          </span>
        </div>
      </div>
      {cc !== null && (
        <div className={cx("row")}><label className={cx("lbl")} htmlFor="cc">Cc</label>
          <div className={cx("flex")} style={{ flexWrap: "nowrap" }}>
            <input className={cx("in")} id="cc" value={cc} onChange={(e) => setCc(e.target.value)} placeholder="e.g. manager@kjsindia.com (customer can see this)" />
            <button className={cx("xbtn")} type="button" aria-label="Remove Cc" onClick={() => setCc(null)}>×</button>
          </div></div>
      )}
      {bcc !== null && (
        <div className={cx("row")}><label className={cx("lbl")} htmlFor="bcc">Bcc</label>
          <div className={cx("flex")} style={{ flexWrap: "nowrap" }}>
            <input className={cx("in")} id="bcc" value={bcc} onChange={(e) => setBcc(e.target.value)} placeholder="e.g. records@kjsindia.com (hidden from customer)" />
            <button className={cx("xbtn")} type="button" aria-label="Remove Bcc" onClick={() => setBcc(null)}>×</button>
          </div></div>
      )}
      {(cc !== null || bcc !== null) && (
        <div className={cx("row")}><span /><span className={cx("small")}>Each customer gets their own email. Cc and Bcc get a copy of <b>every</b> email, and each copy counts toward your daily limit.</span></div>
      )}
    </>
  );
}
