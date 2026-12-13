// Admin dashboard: the boxes of Admin > Dashboard (Needs you, Recent activity, the staff table).
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (frontend/CLAUDE.md item 6). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { HERE } from './here';
export { default as NeedsYou } from './NeedsYou';
export { default as RecentActivity } from './RecentActivity';
export { default as StaffTable } from './StaffTable';
