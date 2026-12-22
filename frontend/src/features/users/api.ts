// Users: staff accounts as Admin > Manage employees sees them.

/** A staff account, as the admin sees it (Users page, User Creation Form). */
export type StaffUser = {
  id: number; name: string; email: string; phone: string | null; role: 'admin' | 'employee'; status: string;
  role_id?: number | null; // their role (Settings > Roles); `role` is the server's full-access flag
  permissions: string[]; created_at: string;
  employee_code: string; branch: string; reporting_to: number | null;
  role_permissions?: string[]; // what their role gives (shown ticked and greyed; never saved as extras)
  date_of_birth?: string | null; // YYYY-MM-DD; only day and month show in the Employees window's birthdays
  job_title: string; // a label ("Sales Executive"); access comes from permissions (and role: "Admin access")
  // The sign-up decision: who approved or rejected it, when, and why it was rejected
  approved_by: number | null; approved_at: string | null; rejection_reason: string | null;
};
