// Users: staff cards, the employee form and the permissions box.
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (uiRestructUpdate.md, rule 2). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as PermissionsBox } from './PermissionsBox';
export { default as UserCard } from './UserCard';
export { usePhoto, uploadPhoto } from './UserCard';
export type * from './UserCard';
export { default as UserForm } from './UserForm';
export * from './api';
