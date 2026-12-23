// Lead harvesting (features/leadHarvest): the KJS lead platform's screens, worked from the portal.
// Every call goes to the portal (/api/v1/lead-harvest/api/...), which checks harvest.view / harvest.work and passes it
// on to the lead platform as the logged-in person (backend/app/services/lead_harvest_service.py). The screens were
// brought over from the lead platform (lead/frontend/src/leads); only this connection part is the portal's own.
import type { BlockEntry, Company, CompanyDetail, Run, Task, PortalState } from "./types";

const base = "/api/v1/lead-harvest";
const LEADS = "/api/leads"; // the lead platform's paths, as the screens were written; the portal serves them under /api
const CSRF = { "x-requested-with": "kjs" }; // the portal refuses a change without it
const READ_MS = 20_000;
const SAVE_MS = 90_000;

/** "/api/leads/tasks" -> "/api/v1/lead-harvest/api/tasks"; other paths (e.g. /people) are the portal's own. */
const url = (path: string) => base + (path.startsWith(LEADS) ? "/api" + path.slice(LEADS.length) : path);

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch(url(path), {
      method,
      credentials: "same-origin",
      headers: { ...CSRF, ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(method === "GET" ? READ_MS : SAVE_MS),
    });
  } catch {
    throw new ApiError(0, method === "GET" ? "The server took too long to answer." : "No clear answer: refresh to check before trying again.");
  }
  if (r.status === 204) return undefined as T;
  const data = (await r.json().catch(() => null)) ?? {};
  if (!r.ok) {
    if (r.status === 401) throw new ApiError(401, "Your session has ended. Please log in again.");
    throw new ApiError(r.status, data.message || `Request failed (${r.status})`); // the portal's {code, message}
  }
  return data as T;
}

/** Portal people who can work leads ("kjs:<id>"), for "Given to". */
export type Person = { id: string; name: string; manager: boolean };
export const people = () => call<Person[]>("GET", "/people");

/** What the agent last told the lead platform (its heartbeat, every minute or so) and its latest failed runs. */
export type AgentReport = {
  online: boolean; last_heartbeat: string | null; version: string | null; recent_errors: Run[];
  info?: Partial<{
    ai: boolean; ai_models: string[]; web_search: boolean; browser: boolean; outbox: number; outbox_refused: number;
    fetch: Partial<Record<"fetched" | "robots_blocked" | "blocked" | "errors", number>>;
  }>;
};

export type LeadFilters = Partial<{
  category: string; status: string; country: string; unit: string; product: string; buyer_type: string;
  min_score: number; verified_only: boolean; in_review: boolean; q: string; task_id: number; follow_up_due: boolean;
  found_from: string; found_to: string; has_purchasing: boolean; has_management: boolean;
  sort: string; offset: number; limit: number;
}>;

export function query(f: LeadFilters): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) if (v !== undefined && v !== "" && v !== false) p.set(k, String(v));
  return p.toString();
}

export const api = {
  leads: (f: LeadFilters) => call<{ total: number; items: Company[] }>("GET", `/api/leads?${query(f)}`),
  alerts: (since?: string) =>
    call<{ now: string; items: Company[]; more: boolean }>("GET", `/api/leads/alerts${since ? `?since=${encodeURIComponent(since)}` : ""}`),
  lead: (id: number) => call<CompanyDetail>("GET", `/api/leads/${id}`),
  updateLead: (id: number, patch: Partial<Pick<Company, "status" | "assigned_to" | "follow_up_at" | "nurture_until" | "in_review">>) =>
    call<CompanyDetail>("PATCH", `/api/leads/${id}`, patch),
  addActivity: (id: number, a: { type: string; body?: string; contact_id?: number; feedback?: "good" | "bad" }) =>
    call<CompanyDetail>("POST", `/api/leads/${id}/activities`, a),
  review: (id: number, approve: boolean) => call<{ approved: boolean }>("POST", `/api/leads/${id}/review?approve=${approve}`),
  merge: (id: number, into: number) => call<CompanyDetail>("POST", `/api/leads/${id}/merge-into/${into}`),
  deleteLead: (id: number, optOut: boolean) => call<void>("DELETE", `/api/leads/${id}?opt_out=${optOut}`),
  exportUrl: (f: LeadFilters) => url(`/api/leads/export.csv?${query(f)}`),
  tasks: () => call<Task[]>("GET", "/api/leads/tasks"),
  createTask: (t: Task) => call<Task>("POST", "/api/leads/tasks", t),
  updateTask: (id: number, t: Task) => call<Task>("PUT", `/api/leads/tasks/${id}`, t),
  deleteTask: (id: number) => call<void>("DELETE", `/api/leads/tasks/${id}`),
  runTask: (id: number) => call<Task>("POST", `/api/leads/tasks/${id}/run`),
  runs: (id: number) => call<Run[]>("GET", `/api/leads/tasks/${id}/runs`),
  blocklist: () => call<BlockEntry[]>("GET", "/api/leads/blocklist"),
  addBlock: (b: Omit<BlockEntry, "id">) => call<BlockEntry>("POST", "/api/leads/blocklist", b),
  deleteBlock: (id: number) => call<void>("DELETE", `/api/leads/blocklist/${id}`),
  reports: (days: number) => call<Record<string, unknown>>("GET", `/api/leads/reports?days=${days}`),
  sendToPortal: (ids: number[]) =>
    call<{ on: boolean; results: Record<string, PortalState> }>("POST", "/api/leads/portal/send", { company_ids: ids }),
  portalState: (ids: number[]) =>
    call<{ on: boolean; items: Record<string, PortalState> }>("GET", `/api/leads/portal/state?ids=${ids.join(",")}`),
  fairContacts: (body: { fair: string; method: string; csv: string }) =>
    call<{ added: number; merged: number; skipped: { row: number; reason: string }[]; skipped_count: number }>(
      "POST", "/api/leads/fair-contacts", body),
  agentStatus: () => call<AgentReport>("GET", "/api/leads/agent-status"),
};

/** Only allow http(s) links in the UI (data comes from the open web). */
export function safeHref(url: string | null | undefined): string | undefined {
  return url && /^https?:\/\//i.test(url) ? url : undefined;
}

export async function downloadCsv(f: LeadFilters) {
  const r = await fetch(api.exportUrl(f), { credentials: "same-origin", signal: AbortSignal.timeout(90_000) });
  if (!r.ok) throw new ApiError(r.status, ((await r.json().catch(() => null)) ?? {}).message || "Export failed");
  const file = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = file;
  a.download = `kjs-leads-${new Date().toISOString().slice(0, 10)}.csv`;
  a.style.display = "none";
  document.body.appendChild(a); // some browsers only download from a link that is on the page
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(file), 60_000);
}
