// Tasks: tasks given to staff and their counts.



// ---------- Tasks ----------
export type Task = {
  id: number; title: string; notes: string; due_at: string | null; status: 'todo' | 'doing' | 'done'; outcome: string;
  source: string; source_ref: string; assignee_id: number; assignee_name: string; created_by_name: string;
  overdue: boolean; completed_at: string | null; created_at: string;
};
export type TaskStats = { total: number; done: number; pending: number; overdue: number };
