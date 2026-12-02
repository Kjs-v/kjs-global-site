// Order boards: the board screen, its history and the plan editor.
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (uiRestructUpdate.md, rule 2). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as BoardDetail } from './BoardDetail';
export { BoardList } from './BoardDetail';
export { default as BoardHistory } from './BoardHistory';
export { default as PlanEditor } from './PlanEditor';
export * from './api';
