// Employee Monitoring > Reports: the answer's shape and its sums (the page draws them).
// Backend: app/services/monitoring_report_service.py (GET /monitoring/reports/team).
export type ReportPerson = {
  user_id: number; name: string; department: string;
  attendance: { present: number; leave: number; absent: number; worked_min: number; break_min: number } | null;
  work: { calls: number; emails: number; tasks_done: number; leads_closed: number } | null;
  /** Minutes are per laptop day. */
  laptop: { days: number; locks: number; productive_pct: number | null; worked_min: number; active_min: number; idle_min: number; productive_min: number; neutral_min: number; unproductive_min: number } | null;
};
export type TeamReport = {
  from: string; to: string; link: 'ok' | 'down' | 'not_set_up'; max_days: number;
  sees: { attendance: boolean; work: boolean }; people: ReportPerson[];
};

export const departments = (people: ReportPerson[]) => [...new Set(people.map((p) => p.department).filter(Boolean))].sort((a, b) => a.localeCompare(b));
export const inDepartment = (people: ReportPerson[], department: string) => (department ? people.filter((p) => p.department === department) : people);
export const perDay = (total: number, days: number) => (days ? Math.round(total / days) : null);

export function dayBars(people: ReportPerson[]) {
  return people.filter((p) => p.laptop !== null).map((p) => ({
    id: p.user_id, name: p.name, productive: p.laptop!.productive_min, other: p.laptop!.neutral_min + p.laptop!.unproductive_min, idle: p.laptop!.idle_min,
  }));
}
