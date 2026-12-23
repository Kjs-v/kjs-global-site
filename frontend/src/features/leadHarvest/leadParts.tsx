'use client';
// Pieces of the lead page (LeadDetail.tsx): its icons, words and small helpers, and the Remove card.
import { useState } from "react";
import { api } from "./api";
import type { Contact, Status } from "./types";
import { parseServerDate } from "./ui";

/** Small line icons (the design board's), drawn in the current text colour. */
export const ICON = {
  target: "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8",
  layers: "M12 3l9 5l-9 5l-9-5zM3 13l9 5l9-5", mail: "M3 6h18v12H3zM3 7l9 6l9-6",
  box: "M3 8l9-5l9 5v8l-9 5l-9-5zM3 8l9 5l9-5M12 13v8", globe: "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  building: "M4 21V5h10v16M14 9h6v12M8 9h2M8 13h2M8 17h2", user: "M12 4a4 4 0 1 0 0 8a4 4 0 1 0 0-8M4 21c1-4 5-6 8-6s7 2 8 6",
  search: "M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14M16 16l5 5", cal: "M4 6h16v15H4zM4 10h16M8 3v5M16 3v5",
  clock: "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M12 7v5l3 2", send: "M21 3L3 11l7 3l3 7z",
  phone: "M5 4h4l2 5l-3 2a11 11 0 0 0 5 5l2-3l5 2v4a2 2 0 0 1-2 2A17 17 0 0 1 3 6a2 2 0 0 1 2-2",
  flag: "M5 21V4h12l-2 4l2 4H5", chat: "M4 5h16v11H9l-5 4z", pin: "M12 21s-7-6-7-11a7 7 0 0 1 14 0c0 5-7 11-7 11zM12 8a2 2 0 1 0 0 4a2 2 0 1 0 0-4",
  x: "M6 6l12 12M18 6L6 18", note: "M5 3h10l4 4v14H5zM9 9h6M9 13h6M9 17h4",
} as const;
export type IconKey = keyof typeof ICON;
export const Ico = ({ d }: { d: IconKey }) => <svg viewBox="0 0 24 24" aria-hidden="true" className="ld-ico"><path d={ICON[d]} /></svg>;

/** Stage colours: a dot beside the name (never colour alone). */
export const STAGE_DOT: Record<Status, string> = {
  new: "#2e90fa", contacted: "#f79009", sample: "#7a5af8", negotiation: "#06aed4", won: "#12b76a", lost: "#f04438", opted_out: "#98a2b3",
};
export const TABS = [["info", "Info"], ["contacts", "Contacts"], ["why", "Why this lead"], ["notes", "Notes"], ["calls", "Call log"], ["follow", "Follow-ups"], ["timeline", "Timeline"]] as const;
export type Tab = (typeof TABS)[number][0];
export const TALK = ["call", "whatsapp", "email"]; // ways of reaching the buyer, logged in the Call log
export const TYPE_WORDS: Record<string, string> = {
  note: "Note", call: "Call", email: "Email", whatsapp: "WhatsApp", feedback: "Feedback", wrong_number: "Wrong number",
  bounce: "Email bounced", status: "Stage",
};

export function waLink(c: Contact, company: string) {
  const digits = (c.phone_e164 || "").replace(/\D/g, "");
  const text = `Hello${c.name ? " " + c.name : ""}, this is KJS India (Hyderabad). We manufacture biscuits, wafers, chocolate and beverage products, including private label. Are you sourcing for ${company}?`;
  return `https://wa.me/${digits}?text=${encodeURIComponent(text)}`;
}

/** "1 day, 15 hours" since a time. */
export function since(s: string, now: number) {
  const mins = Math.max(0, Math.floor((now - parseServerDate(s).getTime()) / 60_000));
  const d = Math.floor(mins / 1440), h = Math.floor((mins % 1440) / 60);
  if (d) return `${d} day${d === 1 ? "" : "s"}${h ? `, ${h} hour${h === 1 ? "" : "s"}` : ""}`;
  return h ? `${h} hour${h === 1 ? "" : "s"}` : `${mins % 60} minutes`;
}

export const strength = (score: number) => (score >= 70 ? "strong" : score >= 40 ? "fair" : "weak");

/** Delete a lead (not a fit) or mark it opted out; asks first. `act` runs the call and goes back to the list. */
export function RemoveCard({ id, act }: { id: number; act: (fn: () => Promise<unknown>, leave?: boolean) => Promise<boolean> }) {
  const [confirmDelete, setConfirmDelete] = useState(false);
  return (
    <section className="ld-card">
      <h2 className="ld-cap">Remove</h2>
      {!confirmDelete ? (
        <button type="button" className="ld-btn ld-danger" onClick={() => setConfirmDelete(true)}>Delete…</button>
      ) : (
        <div className="ld-quick">
          <button type="button" className="ld-btn ld-danger" onClick={() => act(() => api.deleteLead(id, false), true)}>Delete (not a fit)</button>
          <button type="button" className="ld-btn ld-danger" onClick={() => act(() => api.deleteLead(id, true), true)}>Opted out: never contact</button>
          <button type="button" className="ld-btn" onClick={() => setConfirmDelete(false)}>Cancel</button>
        </div>
      )}
    </section>
  );
}
