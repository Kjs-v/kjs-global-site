"use client";

import { type Me } from "./api";
import { cx } from "./ui";

/** "Send to N customers?": how many go out today, Cc/Bcc copies, then Yes, send. */
export default function ConfirmSend({ me, subject, recipients, today, costEach, onClose, onSend }: {
  me: Me; subject: string; recipients: number; today: number; costEach: number; onClose: () => void; onSend: () => void;
}) {
  return (
    <div className={cx("modal")} role="dialog" aria-modal="true" aria-labelledby="cfTitle" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className={cx("sheet")}>
        <h2 id="cfTitle">Send to {recipients} customer{recipients > 1 ? "s" : ""}?</h2>
        <p className={cx("small")} style={{ margin: 0 }}>
          From <b>{me.email}</b>, subject “{subject}”.<br />
          {today >= recipients ? "All of them go out today." :
            `${today} go out today, the other ${recipients - today} tomorrow (your daily limit is ${me.daily_limit}).`}
          {costEach > 1 && ` Cc/Bcc get ${recipients * (costEach - 1)} copies.`}
          {" "}Customers on the unsubscribe list are skipped automatically.
        </p>
        <div className={cx("flex")} style={{ justifyContent: "flex-end" }}>
          <button className={cx("btn")} type="button" onClick={onClose}>Not yet</button>
          <button className={cx("btn primary")} type="button" autoFocus onClick={onSend}>Yes, send</button>
        </div>
      </div>
    </div>
  );
}
