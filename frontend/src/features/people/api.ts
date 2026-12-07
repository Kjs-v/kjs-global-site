// The Employees window (attendance page): its types and calls. Server: backend/app/api/v1/endpoints/people.py.
import { api } from '@/shared/lib/api';

export type DayState = 'present' | 'leave' | 'half_day' | 'not_joined' | 'holiday' | 'off' | 'not_in_yet' | 'absent';

/** Someone in the trees. `can_open` only for people who may manage (people.manage). */
export type PersonRow = {
  id: number; name: string; job_title: string; department: string | null; manager_id: number | null; top: boolean;
  state: DayState; check_in: string | null; birthday: string | null; birthday_in_days: number | null; can_open?: boolean;
  access_locked?: 'role' | 'manage' | null; // why the tick can't change it: their role, or people.manage opens it
};

/** Someone waiting to be placed, or removed (Manage tab only). */
export type Brief = { id: number; name: string; job_title: string; department: string | null; manager_id: number | null; can_open: boolean };

export type Overview = {
  today: string; departments: string[]; birthday_days: number; birthday_soon_days: number; can_manage: boolean;
  can_remove: boolean; can_restore: boolean; // remove needs staff.approve too; restore is for admins only
  people: PersonRow[]; waiting: Brief[]; removed: Brief[];
};

/** What a change answers (the person after it). */
export type Changed = { id: number; name: string; placed: boolean; department: string | null; manager_id: number | null; moved?: number[] };

export const getOverview = () => api<Overview>('/people');

/** Place or move: send only what changes. manager_id null = top of the tree (admins only). */
export const place = (id: number, body: { department?: string; manager_id?: number | null }) =>
  api<Changed>(`/people/${id}`, { method: 'PATCH', body });

export const setAccess = (id: number, allowed: boolean) =>
  api<Changed>(`/people/${id}/access`, { method: 'PUT', body: { allowed } });

export const removePerson = (id: number) => api<Changed>(`/people/${id}/remove`, { method: 'POST' });

export const restorePerson = (id: number) => api<Changed>(`/people/${id}/restore`, { method: 'POST' });
