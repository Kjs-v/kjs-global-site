// Roles: Settings > Roles (the roles and their permissions) and the role picker for a person.
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (frontend/CLAUDE.md item 6). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as RolePicker } from './RolePicker';
export { default as PermissionList } from './PermissionList';
export { default as RolesAdmin } from './RolesAdmin';
export { default as ProtectedAdmin } from './ProtectedAdmin';
export * from './api';
export * from './roles';
