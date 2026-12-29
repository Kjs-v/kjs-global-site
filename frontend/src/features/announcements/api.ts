// Announcements to all staff (backend/app/api/v1/endpoints/announcements.py).
import { api } from '@/shared/lib/api';

/** read = opening it is enough; ack = an "I have read this" button. */
export type Kind = 'read' | 'ack';
export type Draft = { title: string; body: string; kind: Kind; email: boolean };
export type Sent = { id: number; title: string; kind: Kind; email: boolean; sent_at: string; sender: string | null; people: number; read: number; acked: number };
export type AnnouncementsPageData = { title_max: number; body_max: number; people: number; email_works: boolean; items: Sent[]; more: boolean };
export type Person = { id: number; name: string; read_at: string | null; acked_at: string | null };
export type Announcement = { id: number; title: string; body: string; kind: Kind; sent_at: string; sender: string | null; for_me: boolean; read_at: string | null; acked_at: string | null };

export const announcementsApi = {
  page: (before?: number) => api<AnnouncementsPageData>(`/announcements${before ? `?before=${before}` : ''}`),
  send: (d: Draft & { send_key: string }) => api<Sent>('/announcements', { method: 'POST', body: d }),
  people: (id: number) => api<Person[]>(`/announcements/${id}/people`),
  get: (id: string) => api<Announcement>(`/announcements/${encodeURIComponent(id)}`),
  read: (id: number) => api<Announcement>(`/announcements/${id}/read`, { method: 'POST' }),
  ack: (id: number) => api<Announcement>(`/announcements/${id}/ack`, { method: 'POST' }),
};
