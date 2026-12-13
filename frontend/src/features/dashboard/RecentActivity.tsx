'use client';
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Card } from '@/shared/ui/ui';
import { api } from '@/shared/lib/api';
import Loading from '@/shared/ui/Loading';
import { ago } from '@/shared/lib/needs-you';
import { actionWords } from '@/shared/lib/plain-words';
import { useNow } from '@/shared/lib/now';

type AuditRow = { id: number; at: string; actor_label: string; action: string };

/** The latest changes (the Activity log's newest), in plain words. A failed load hides the box's list, not the page. */
export default function RecentActivity() {
  const [rows, setRows] = useState<AuditRow[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    api<AuditRow[]>('/admin/audit?limit=6').then(setRows).catch(() => setFailed(true));
  }, []);
  const now = useNow(60_000); // "5 min ago" moves on every minute
  return (
    <Card title="Recent activity" action={<Link href="/admin/audit" className="text-[13px] font-semibold text-portal-gold-text hover:underline">Activity log ›</Link>}>
      {failed ? <p className="text-sm text-portal-muted">Could not load the latest changes.</p>
        : rows === null ? <Loading />
        : rows.length === 0 ? <p className="text-sm text-portal-muted">Nothing logged yet.</p> : (
          <ol className="space-y-2.5">
            {rows.map((r) => (
              <li key={r.id} className="flex gap-3 text-sm">
                <span aria-hidden className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-portal-gold" />
                <div className="min-w-0 flex-1">
                  <p className="text-portal-ink"><b className="font-semibold">{r.actor_label}</b> · {actionWords(r.action)}</p>
                  <p className="text-xs text-portal-muted"><time dateTime={r.at}>{ago(r.at, now)}</time></p>
                </div>
              </li>
            ))}
          </ol>
        )}
    </Card>
  );
}
