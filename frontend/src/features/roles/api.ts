// Roles: what the API sends (backend role_service; routes /admin/roles, /admin/roles/people/{id}).

export type Role = {
  id: number; name: string; permissions: string[];
  is_locked: boolean; // the Super admin role: can't be edited, emptied or deleted
  is_default: boolean; // new sign-ups get it
  version: number; // sent back on save: someone else's save in between is refused, never overwritten
  people: number;
  can_give?: boolean; // the server's answer: may the person asking give this role (protected permissions, plan F)
};
