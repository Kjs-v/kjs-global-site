// Attendance: today's card, punches, week and month, regularizations, holidays, shifts and leave.
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (uiRestructUpdate.md, rule 2). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as TodayCard } from './TodayCard';
export * from './api';
