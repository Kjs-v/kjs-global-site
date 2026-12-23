// The Lead finder pages: four, one menu link each (/admin/lead-harvest/<view>, menu group "Lead finder" in
// shells/portal/nav.ts, which lists the same ids). The other screens are tabs inside them (?tab=...):
// Prospects holds every lead list and the review queue; Search tasks holds the block list and fair contacts.
import type { LeadFilters } from "./api";

export const VIEWS = {
  prospects: { title: "Prospects", sub: "Every buyer the agent found, by list." },
  tasks: { title: "Search tasks", sub: "What the agent looks for, and what it must never bring back." },
  reports: { title: "Reports", sub: "Which sources and countries bring good leads." },
  agent: { title: "Agent", sub: "The program that finds leads. Read-only: its keys and settings stay in the agent's own .env file." },
} as const;

export type View = keyof typeof VIEWS;

export const isView = (v: unknown): v is View => typeof v === "string" && Object.prototype.hasOwnProperty.call(VIEWS, v);

/** Tabs of Prospects. `list` = the lead list's filter; Review queue has its own cards. */
export const LISTS = {
  active: { label: "Active demand", sub: "Buyers asking to buy now, and tenders. Contact these first.", list: { category: "active_demand" } as LeadFilters },
  prospect: { label: "Prospects", sub: "Companies that fit your buyer profile and have a contact. Best score first.", list: { category: "prospect" } as LeadFilters },
  needs: { label: "Needs contact", sub: "Good-fit companies with no email or phone yet. The agent tries again every 30 days.", list: { category: "needs_contact" } as LeadFilters },
  review: { label: "Review queue", sub: "Low-score leads and possible duplicates. Approve, merge or reject.", list: { in_review: true } as LeadFilters },
} as const;
export type ListTab = keyof typeof LISTS;

/** Tabs of Search tasks. `manage`: only harvest.manage sees the tab. */
export const TASK_TABS = {
  tasks: { label: "Search tasks", sub: "Tell the agent who to look for. It runs each task on its schedule.", manage: false },
  block: { label: "Block list", sub: "The agent never brings these back as leads.", manage: false },
  fair: { label: "Fair contacts", sub: "People who gave KJS their card at a fair and agreed to be contacted.", manage: true },
} as const;
export type TaskTab = keyof typeof TASK_TABS;

export const isTab = <T extends object>(tabs: T, v: unknown): v is keyof T =>
  typeof v === "string" && Object.prototype.hasOwnProperty.call(tabs, v);

/** What each list means, in the order the lead platform decides (lead/backend: scoring.category_for, service.py):
 *  1. the agent is unsure -> Review queue (and nowhere else until a manager decides);
 *  2. else a buy request or tender -> Active demand; 3. else an email or phone -> Prospects; 4. else Needs contact.
 *  So a lead is always in exactly one list. */
export const LIST_MEANING: Record<ListTab, { what: string; how: string; todo: string; next: string }> = {
  active: {
    what: "The company is asking to buy right now.",
    how: "The agent found a buy request or a tender from them (news and buy-request feeds, tender sites).",
    todo: "Call or email today: these go cold fast.",
    next: "Stays here; work it through the sales pipeline.",
  },
  prospect: {
    what: "A company that fits as a buyer and can be reached, but has not asked to buy.",
    how: "Right products and buyer type (importer, distributor, chain…) and a usable email or phone was found.",
    todo: "Work down the list, best score first.",
    next: "Moves to Active demand if the agent later finds a buy request from them.",
  },
  needs: {
    what: "A company that fits as a buyer, but no email or phone was found yet.",
    how: "Same fit as a prospect, but its website and the web gave no usable contact.",
    todo: "Try LinkedIn or its contact form from the lead page, or skip it.",
    next: "The agent looks again every 30 days; with a contact it moves to Prospects.",
  },
  review: {
    what: "The agent is not sure about this lead, so a manager decides first.",
    how: "A possible duplicate of a lead you have, a score below the search task's minimum, or an unexpected buyer type.",
    todo: "Managers: Approve, Merge or Reject.",
    next: "Approve puts it in its list (Active demand, Prospects or Needs contact); Reject deletes it. Until then it shows in no other list.",
  },
};

/** The one list a lead is in. */
export function listOf(lead: { in_review: boolean; category: string }): ListTab {
  if (lead.in_review) return "review";
  return lead.category === "active_demand" ? "active" : lead.category === "needs_contact" ? "needs" : "prospect";
}

/** The list it goes to when approved (its category). */
export const homeOf = (lead: { category: string }): ListTab => listOf({ in_review: false, category: lead.category });
