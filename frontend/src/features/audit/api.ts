// Activity log: types and calls. One page at a time (page size: config/audit.ini, sent back by the API).
import { api } from '@/shared/lib/api';

export type AuditRow = {
  id: number;
  at: string;
  actor_label: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  after: Record<string, unknown> | null;
};

export type AuditPage = { rows: AuditRow[]; total: number; page: number; page_size: number };

export const loadAuditPage = (page: number) => api<AuditPage>(`/admin/audit/page?page=${page}`);
