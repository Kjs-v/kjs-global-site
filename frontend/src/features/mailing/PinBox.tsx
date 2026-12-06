"use client";

import { useState } from "react";
import { api, connectUrl, type Access } from "./api";
import { cx, Icon } from "./ui";

type Props = { access: Access; onDone: () => void; onSignOut: () => void; themeButton?: React.ReactNode };

const pinInput = (value: string, set: (v: string) => void, label: string, autoFocus = false) => (
  <input className={cx("in")} type="password" inputMode="numeric" autoComplete="off" maxLength={6}
         aria-label={label} placeholder={label} value={value} autoFocus={autoFocus}
         style={{ maxWidth: 220, textAlign: "center", letterSpacing: 6, fontSize: 20 }}
         onChange={(e) => set(e.target.value.replace(/\D/g, ""))} />
);

/** Shown after Google sign-in: make a Mailing PIN the first time, then enter it to open Mailing. */
export default function PinBox({ access, onDone, onSignOut, themeButton }: Props) {
  const [making, setMaking] = useState(!access.pin_set);
  const [pin, setPin] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (making && pin !== again) { setError("The two PINs are not the same."); return; }
    setBusy(true);
    try {
      await api.post(making ? "/auth/pin/set" : "/auth/pin/unlock", { pin });
      onDone();
    } catch (err) {
      setError((err as Error).message);
      setPin(""); setAgain("");
      onDone(); // reloads /me: shows "too many tries" when that happens
    } finally {
      setBusy(false);
    }
  }

  const google = (
    <a className={cx("btn")} href={connectUrl(access.email)}>Sign in with Google again</a>
  );

  return (
    <main className={cx("connect")}>
      <span className={cx("appic")}><Icon name="lock" /></span>
      <h1>{making ? (access.pin_set ? "Set a new Mailing PIN" : "Make your Mailing PIN") : "Enter your Mailing PIN"}</h1>
      <p className={cx("small")} style={{ margin: 0 }}>{access.email}</p>

      {access.pin_blocked && !making ? (
        <>
          <div className={cx("toast bad")}>Too many wrong PINs. Sign in with Google again, then set a new PIN.</div>
          {google}
        </>
      ) : (
        <form onSubmit={submit} style={{ display: "flex", flexDirection: "column", gap: 10, alignItems: "center", width: "100%" }}>
          {making && (
            <p className={cx("small")} style={{ margin: 0 }}>
              4 to 6 digits. Only you should know it. Easy ones like 0000 or 1234 are not allowed.
            </p>
          )}
          {pinInput(pin, setPin, "PIN", true)}
          {making && pinInput(again, setAgain, "PIN again")}
          {error && <div className={cx("toast bad")}>{error}</div>}
          <button className={cx("btn primary")} type="submit" disabled={busy || pin.length < 4}>
            {busy ? "Please wait…" : making ? "Save PIN" : "Open Mailing"}
          </button>
        </form>
      )}

      {!making && !access.pin_blocked && (
        access.can_reset_pin
          ? <button className={cx("btn link")} type="button" onClick={() => { setMaking(true); setError(""); }}>Forgot PIN? Set a new one</button>
          : <span className={cx("small")}>Forgot your PIN? <a className={cx("btn link")} href={connectUrl(access.email)}>Sign in with Google again</a> to set a new one.</span>
      )}
      {making && access.pin_set && (
        <button className={cx("btn link")} type="button" onClick={() => { setMaking(false); setError(""); }}>Back</button>
      )}

      <div className={cx("flex")}>
        <button className={cx("btn link")} type="button" onClick={onSignOut}>Not you? Sign out</button>
        {themeButton}
      </div>
    </main>
  );
}
