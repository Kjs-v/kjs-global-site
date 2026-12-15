// Notifications: notice pop-ups and the report-a-problem button.
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (frontend/CLAUDE.md item 6). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as NoticePopups } from './NoticePopups';
export { default as ReportProblem } from './ReportProblem';
export * from './api';
export * from './notice-popups';
export * from './attention';
export { mentionsSeen, useMentionAttention, useMentionsWaiting, useTabHidden } from './useMentionAttention';
