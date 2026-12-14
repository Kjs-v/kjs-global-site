// Activity log (/admin/audit): every change, one page at a time.
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (frontend/CLAUDE.md item 6).
export { default as ActivityLog } from './ActivityLog';
export type { AuditRow, AuditPage } from './api';
