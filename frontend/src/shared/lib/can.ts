// Who may do what, in one place (Part 3, roles). Pages ask by permission, never by a role's name.
// - can(me, permission): the person has this permission (from their role or their own extra ticks; the server sends
//   the whole list in "who am I").
// - fullAccess(me): the server's own "full access" flag (users.role "admin": a role that gives everything an admin had).
//   Some server checks still use it (monitoring of everyone, existing accounts are an admin's to change): use it only
//   to match those, so a button never shows where the server would refuse.
import type { Me } from './api';

export function can(me: Pick<Me, 'permissions'> | null | undefined, permission: string): boolean {
  return Array.isArray(me?.permissions) && me.permissions.includes(permission);
}

export function fullAccess(me: Pick<Me, 'role'> | null | undefined): boolean {
  return me?.role === 'admin';
}

/** The role's name to show ("HR", "Manager"); an account the server sent no role name for: Admin or Staff. */
export function roleLabel(person: { role?: string | null; role_name?: string | null } | null | undefined): string {
  const name = typeof person?.role_name === 'string' ? person.role_name.trim() : '';
  if (name) return name;
  return person?.role === 'admin' ? 'Admin' : 'Staff';
}
