// The Employees window on the attendance page (lists, trees, birthdays, the Manage tab).
// The front door of this feature: server files outside it import from here; browser files ('use client') import the
// exact public file, e.g. '@/features/people/PeopleDialog' (frontend/CLAUDE.md item 6).
export { default as PeopleDialog } from './PeopleDialog';
export * from './api';
export * from './hierarchy';
