// The office TV screen (/screen) and, later, its Manage dashboard page.
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (frontend/CLAUDE.md item 6).
export { ScreenTv } from './ScreenTv';
export type { ScreenConfig } from './api';
export { default as ManageScreen } from './ManageScreen';
