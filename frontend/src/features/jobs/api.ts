// Background jobs: what the API sends (backend jobs_service and config_override_service; routes /admin/jobs...).

export type Job = {
  name: string;
  about: string;
  area: string | null; // the portal area it belongs to (modules.ini), if any
  area_level: 'on' | 'admin' | 'off' | null;
  any_time: boolean; // also runs outside job hours (e.g. emails)
  enabled: boolean;
  last_started_at: string | null;
  last_finished_at: string | null;
  last_status: '' | 'ok' | 'failed' | 'timeout' | 'cancelled' | 'skipped';
  last_result: Record<string, unknown> | null;
  last_error: string;
  last_manual: boolean;
  saved_at: string | null; // moves with every saved run or skipped click
  manual_running: boolean; // a Run now started from the page is still going
};

export type JobsPage = {
  jobs_enabled: boolean; // app.ini master switch
  in_job_hours: boolean;
  jobs_hours: string;
  interval_seconds: number;
  job_timeout_seconds: number; // app.ini: a run is stopped after this (the page waits as long for Run now)
  jobs: Job[];
};

export type JobSetting = {
  setting: string; // e.g. sla.respond_minutes
  value: unknown;
  default: unknown;
  source: 'env' | 'portal' | 'ini' | 'default';
  portal_value: string | null;
  file: string;
  locked_by_env: boolean;
  note: string;
  type: string;
  ge?: number; gt?: number; le?: number; lt?: number; pattern?: string;
};
