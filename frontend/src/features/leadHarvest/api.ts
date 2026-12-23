// Lead harvesting (features/leadHarvest): the KJS lead platform's screens, worked from the portal.
// Every call goes to the portal (/api/v1/lead-harvest/api/...), which checks harvest.view / harvest.work and passes it
// on to the lead platform as the logged-in person (backend/app/services/lead_harvest_service.py). The screens were
// brought over from the lead platform (lead/frontend/src/leads); only this connection part is the portal's own.
import { ApiFailure, api as portal } from "@/shared/lib/api";
import { saveFile } from "@/shared/lib/saveFile";
import type { BlockEntry, Company, CompanyDetail, Run, Task, PortalState } from "./types";

const LEADS = "/api/leads"; // the lead platform's paths, as the screens were written; the portal serves them under /api

/** "/api/leads/tasks" -> "/lead-harvest/api/tasks"; other paths (e.g. /people) are the portal's own. */
const url = (path: string) => "/lead-harvest" + (path.startsWith(LEADS) ? "/api" + path.slice(LEADS.length) : path);

/** The portal's own api(): its time limits, "Not available yet" screen, start-up message and error codes. The screens show
 * an error's message as it is, so a lost connection gets words of our own, not the browser's "Failed to fetch". */
const call = <T>(method: string, path: string, body?: unknown) =>
  portal<T>(url(path), { method, body }).catch((e): never => {
    throw e instanceof ApiFailure ? e : new Error("Could not reach the server. Check your connection and try again.");
  });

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

/** The list with these filters as a CSV (needs leads.download). */
export const downloadCsv = (f: LeadFilters) =>
  saveFile(url(`/api/leads/export.csv?${query(f)}`), `kjs-leads-${new Date().toISOString().slice(0, 10)}.csv`);
