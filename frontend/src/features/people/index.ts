// Employees › Team (/admin/people): lists, trees, birthdays, the Manage tab.
// The front door of this feature: server files outside it import from here; browser files ('use client') import the
// exact public file, e.g. '@/features/people/PeopleView' (frontend/CLAUDE.md item 6).
export { default as PeopleView } from './PeopleView';
export { default as PeopleWindow } from './PeopleWindow';
export * from './api';
export * from './hierarchy';
