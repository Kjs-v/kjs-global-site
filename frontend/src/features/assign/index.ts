// Auto-assign: buyer records given to staff in daily batches.
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (frontend/CLAUDE.md item 6). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export * from './api';
export { default as ExportRecords } from './ExportRecords';
