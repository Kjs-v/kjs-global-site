// Meetings, online and offline (attendance page button and the Meetings page). Backend:
// app/services/meeting_service.py. In a meeting the laptop is not tracked and never locks; the time counts as
// productive. The minutes of meeting (MoM) are written when it ends.
import type { Me } from '@/shared/lib/api';

export type MeetingKind = 'online' | 'office' | 'outside';
export const KIND_LABEL: Record<MeetingKind, string> = {
  online: 'Online',
  office: 'Offline, in the office',
  outside: 'Offline, outside (client visit)',
};

export type Meeting = {
  id: number; user_id: number; name: string; kind: MeetingKind; title: string;
  started_at: string; ended_at: string | null; end_source: string; minutes: number;
  mom: string | null; mom_pending: boolean; approval: '' | 'pending' | 'approved' | 'rejected';
  decision_comment: string | null; from_unlock: boolean; mine: boolean;
};
export type MeetingList = {
  meetings: Meeting[]; waiting: Meeting[]; total_minutes: number; mom_pending: number;
  approval_after_minutes: number; mom_min_chars: number;
};
/** The meeting on the attendance page's "today" answer. */
export type OpenMeeting = { id: number; since: string; kind: MeetingKind; title: string };

/** May this person START a meeting? An answer without `meetings` (an older server) = no. */
export function canStartMeeting(me: Pick<Me, 'modules'>): boolean {
  return me.modules?.meetings === true;
}

export const END_LABEL: Record<string, string> = {
  button: '', check_out: 'ended by check-out', auto: 'ended by itself', rejected: 'rejected: ended at the approval mark',
  unlock: 'from a laptop unlock',
};

/** "1 h 05 min", "45 min". */
export function duration(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return h ? `${h} h ${String(m).padStart(2, '0')} min` : `${m} min`;
}
