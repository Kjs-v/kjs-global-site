// What the logged-in person may do on the Lead harvesting screens, set by the page from their portal permissions
// (harvest.view / harvest.work / harvest.manage). The portal backend and the lead platform check it again: this only
// hides buttons that would be refused anyway.
export type Access = {
  me: string; // "kjs:<user id>", the id the lead platform knows this person by
  work: boolean; // notes, calls, status, follow-ups, send to the portal
  manage: boolean; // search tasks, block list, review queue, fair contacts, giving leads to anyone
  download: boolean; // Export to Excel (leads.download, as on the Leads page)
  names: Record<string, string>; // "kjs:<id>" -> name, for "Given to" and the activity list
};

let current: Access = { me: "", work: false, manage: false, download: false, names: {} };

export function setAccess(a: Access) {
  current = a;
}

export const access = () => current;

/** A person's name for an id the lead platform stored ("kjs:12" -> "Asha"); old ids ("admin") show as they are. */
export const nameOf = (id: string | null | undefined) => (id ? current.names[id] || id : "");

/** Who a lead may be given to: a manager picks anyone; others take it themselves (the lead platform's rule). */
export function givable(now: string | null): [string, string][] {
  const ids = current.manage ? Object.keys(current.names) : [current.me];
  if (now && !ids.includes(now)) ids.push(now);
  return ids.map((id) => [id, nameOf(id)] as [string, string]).sort((a, b) => a[1].localeCompare(b[1]));
}
