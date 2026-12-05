// Every call goes to /api/mail/* on the same address the page is on. That address forwards /api/mail/*
// to the mail backend's /api/*: this app's next.config.ts does it here, the portal's next.config does it
// once Mailing is inside the portal (docs/PORTAL_INTEGRATION.md). So the screens never call the portal's /api.

export const API_BASE = "/api/mail";
export const SIGNED_OUT_EVENT = "kjs-mail-signed-out";
export const LOCKED_EVENT = "kjs-mail-locked"; // PIN needed again, or Mailing was turned off
let lastLocked = 0;

// Unsent drafts are kept per person, so the next person on a shared PC never sees them.
const DRAFT_PREFIX = "kjs-mailing-draft";
export const draftKey = (email: string) => `${DRAFT_PREFIX}:${email.toLowerCase()}`;
/** Remove every saved draft in this browser (on sign-out). Also the old shared one. */
export function clearDrafts() {
  try {
    Object.keys(localStorage).filter((k) => k.startsWith(DRAFT_PREFIX)).forEach((k) => localStorage.removeItem(k));
  } catch { /* private mode */ }
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, credentials: "same-origin", headers: {} };
  if (body instanceof FormData) {
    init.body = body;
  } else if (body !== undefined) {
    init.body = JSON.stringify(body);
    (init.headers as Record<string, string>)["Content-Type"] = "application/json";
  }
  let res: Response;
  try {
    res = await fetch(API_BASE + path, init);
  } catch {
    throw new ApiError(0, "Can't reach the mail server. Check your internet and try again.");
  }
  // Not signed in to Mailing: the app shows its "Connect with mail" box (no jump to another page,
  // because inside the portal /login is the portal's own page).
  if (res.status === 401 && typeof window !== "undefined") window.dispatchEvent(new Event(SIGNED_OUT_EVENT));
  // 423 = enter the Mailing PIN, 403 on a normal call = Mailing turned off: the app reloads /me and shows the box
  // Safety: never for /me itself (that would ask /me again and again), and at most once every 5 seconds.
  if ((res.status === 423 || res.status === 403) && !path.startsWith("/auth/") && !path.startsWith("/me")
      && typeof window !== "undefined" && Date.now() - lastLocked > 5000) {
    lastLocked = Date.now();
    window.dispatchEvent(new Event(LOCKED_EVENT));
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    let msg = `Something went wrong (${res.status}).`;
    if (data && typeof data.detail === "string") msg = data.detail;
    else if (data && Array.isArray(data.detail)) msg = data.detail.map((d: { msg: string }) => d.msg).join(", ");
    throw new ApiError(res.status, msg);
  }
  return data as T;
}

export const api = {
  get: <T>(p: string) => call<T>("GET", p),
  post: <T>(p: string, b?: unknown) => call<T>("POST", p, b ?? {}),
  del: <T>(p: string) => call<T>("DELETE", p),
};

/** Address of the Google sign-in (which also connects the mailbox). */
export function connectUrl(hint = ""): string {
  return `${API_BASE}/auth/google/login${hint ? `?hint=${encodeURIComponent(hint)}` : ""}`;
}

/** What /me says before the PIN is entered. */
export type Access = {
  email: string; name: string; picture: string;
  allowed: boolean;        // false = an admin turned Mailing off for this person
  pin_set: boolean; locked: boolean;
  can_reset_pin: boolean;  // just signed in with Google, so a new PIN may be set
  pin_blocked: boolean;    // too many wrong PINs: sign in with Google again
};

export type Me = Access & {
  admin: boolean; connected: boolean; notice: string;
  sent_today: number; daily_limit: number; queued: number; unread_replies: number; customers: number;
  limits: { max_attach_mb: number; max_upload_mb: number; blocked_extensions: string[]; max_paste_lines: number };
  translate: boolean;
};

export type Customer = { id: number; name: string; email: string; company: string; source: string; unsubscribed: boolean };
export type CompanyCount = { company: string; count: number };
export type ImportResult = { added: number; duplicates: number; invalid: string[]; invalid_count: number; unsubscribed: number };
export type Attachment = { id: number; filename: string; size: number; url: string };

export type CampaignRow = {
  id: number; subject: string; language: string; cancelled: boolean; created_at: string;
  total: number; queued: number; sent: number; failed: number; bounced: number; skipped: number; cancelled_count?: number;
  opened: number; clicked: number; replied: number; unsubscribed: number;
};

export type MessageRow = {
  id: number; to_email: string; to_name: string; company: string; status: string; error: string;
  sent_at: string | null; opened_at: string | null; open_count: number; clicked_at: string | null;
  click_count: number; replied_at: string | null; unsubscribed_at: string | null;
};

export type ReplyRow = {
  id: number; from_email: string; from_name: string; company: string; subject: string; body_text: string;
  read: boolean; answered: boolean; is_bounce: boolean; to_email: string; received_at: string;
};

export type Selection = { excludeCompanies: string[]; excludeIds: { id: number; company: string }[] };

export function size(b: number): string {
  return b < 1024 * 1024 ? `${Math.max(1, Math.round(b / 1024))} KB` : `${(b / 1024 / 1024).toFixed(1)} MB`;
}

export function when(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const today = new Date();
  return d.toDateString() === today.toDateString()
    ? d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString([], { day: "numeric", month: "short" }) + " " +
      d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
