'use client';
// For people who may see Employee Monitoring: keeps the menu badge's number (lib/monitoring.ts), and when the monitoring server rings someone's bell (an unlock request),
// ask the portal's "anything new?" check at once instead of waiting for its 30-second tick (lib/updates.ts),
// so the bell shows it immediately. Draws nothing.
import { useEffect } from 'react';
import { canSee } from '@/shared/lib/modules';
import { MONITOR_PERMS, monitorCount, useMonitorChanges } from '@/lib/monitoring';
import { pokeUpdates } from '@/lib/updates';
import type { Me } from '@/shared/lib/api';

export default function MonitorBell({ me }: { me: Me }) {
  const enabled = canSee(me, 'monitoring') && me.permissions.some((p) => MONITOR_PERMS.includes(p));
  useMonitorChanges(['bell'], () => { pokeUpdates(); }, enabled);
  useMonitorChanges(['unlock', 'alerts'], () => { monitorCount.load(); }, enabled);
  useEffect(() => { if (enabled) monitorCount.load(); else monitorCount.clear(); }, [enabled, me.id]);
  return null;
}
