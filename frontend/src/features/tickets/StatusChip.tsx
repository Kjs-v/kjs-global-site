// A ticket's status as a coloured pill: a dot while the ticket is open, a tick once it is finished. The words
// always say the status, so the colour is never the only sign. Colours (light and dark): app/globals.css.
import { isDone, statusColor, type TicketSettings } from './tickets';

const TICK = <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="4" aria-hidden="true"><path d="M5 12l5 5L20 7" /></svg>;

export default function StatusChip({ settings, status, w }: {
  settings: Pick<TicketSettings, 'statuses'> | null | undefined; status: string; w: (x: string) => string;
}) {
  return (
    <span className={`status-chip status-${statusColor(settings, status)}`}>
      {isDone(settings, status) ? TICK : <span aria-hidden className="status-mark" />}
      {w(status)}
    </span>
  );
}
