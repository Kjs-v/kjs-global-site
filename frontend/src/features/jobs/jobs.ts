// Plain words for the job list (display only; the server names stay the key).

const JOB_TITLES: Record<string, string> = {
  auto_assign: 'Auto-assign records',
  board_alerts: 'Order board alerts',
  send_emails: 'Send emails',
  error_alerts: 'Error alerts',
  break_reminders: 'Break reminders',
  break_limit: 'Breaks: end at the daily limit',
  meeting_approval: 'Meetings: ask for approval',
  meeting_mom_reminders: 'Meetings: remind about minutes',
  meetings_from_unlocks: 'Meetings: from approved laptop unlocks',
  monitoring_auto_out: 'Monitoring: auto check-out',
  monitoring_events_purge: 'Monitoring: delete old events',
  monitoring_alerts_catchup: 'Monitoring: missed alerts',
  notification_copies_purge: 'Delete old team-activity copies',
  purge_deleted_files: 'Remove deleted files from storage',
  site_events_cleanup: 'Delete old website visits',
  ticket_watch: 'Tickets: P1 alerts, auto-assign, escalation',
  leads_take_back: 'Leads page: take back unanswered enquiries',
};

export const jobTitle = (name: string) => JOB_TITLES[name] ?? name.replace(/_/g, ' ');

/** "respond_minutes" -> "Respond minutes" */
export const settingLabel = (setting: string) => {
  const key = setting.split('.').slice(1).join('.').replace(/_/g, ' ');
  return key.charAt(0).toUpperCase() + key.slice(1);
};

/** The allowed range in words, from the server's bounds ("1 to 30", "at least 1", "HH:MM"). */
export function rangeText(s: { type: string; ge?: number; gt?: number; le?: number; lt?: number; pattern?: string }): string {
  if (s.pattern) return 'HH:MM, 24-hour';
  const lo = s.ge ?? (s.gt !== undefined ? s.gt + 1 : undefined);
  const hi = s.le ?? (s.lt !== undefined ? s.lt - 1 : undefined);
  if (lo !== undefined && hi !== undefined) return `${lo} to ${hi}`;
  if (lo !== undefined) return `at least ${lo}`;
  if (hi !== undefined) return `at most ${hi}`;
  return '';
}

/** What the last run said, in a few words. */
export function resultText(r: Record<string, unknown> | null | undefined): string {
  if (!r || typeof r !== 'object') return '';
  return Object.entries(r)
    .filter(([, v]) => v === null || ['string', 'number', 'boolean'].includes(typeof v))
    .map(([k, v]) => `${k.replace(/_/g, ' ')}: ${String(v)}`)
    .join(' · ');
}
