// The Timeline Graphic Bar of the attendance List view (moved from the attendance page as is).
/** The Timeline Graphic Bar matching the reference with start dot, green bar, and coral end dot */
export default function TimelineBar({
  checkIn,
  checkOut,
  isToday,
  punches,
}: {
  checkIn: string;
  checkOut: string | null;
  isToday: boolean;
  punches?: Array<{ type: string; time: string }>;
}) {
  const toPct = (t: string) => {
    const parts = t.split(':');
    const h = Number(parts[0]) || 0;
    const m = Number(parts[1]) || 0;
    // Base 08:00 to 20:00 (12 hours workday span)
    const hoursFrom8 = h + m / 60 - 8;
    return Math.min(96, Math.max(4, (hoursFrom8 / 12) * 92 + 4));
  };

  // Build sessions from punches if available
  const sessions: Array<{ inTime: string; outTime: string | null; isInProgress: boolean }> = [];
  if (punches && punches.length > 0) {
    let curIn: string | null = null;
    for (const p of punches) {
      if (p.type === 'in') {
        curIn = p.time;
      } else if (p.type === 'out' && curIn) {
        sessions.push({ inTime: curIn, outTime: p.time, isInProgress: false });
        curIn = null;
      }
    }
    if (curIn) {
      sessions.push({ inTime: curIn, outTime: null, isInProgress: isToday });
    }
  }

  if (sessions.length === 0) {
    sessions.push({ inTime: checkIn, outTime: checkOut, isInProgress: !checkOut && isToday });
  }

  const nowIstStr = isToday
    ? new Date().toLocaleTimeString('en-US', {
        timeZone: 'Asia/Kolkata',
        hour12: false,
        hour: '2-digit',
        minute: '2-digit',
      })
    : null;

  return (
    <>
      {sessions.map((s, idx) => {
        const left = toPct(s.inTime);
        let right = left + 8;
        if (s.outTime) {
          right = toPct(s.outTime);
        } else if (s.isInProgress && nowIstStr) {
          right = Math.max(left + 6, toPct(nowIstStr));
        }
        const width = Math.max(3, right - left);

        return (
          <div
            key={idx}
            className="absolute h-[2px] bg-[#9FD8A3] flex items-center justify-between pointer-events-none"
            style={{ left: `${left}%`, width: `${width}%` }}
          >
            {/* Green start dot */}
            <span className="h-2 w-2 rounded-full bg-[#6BBF72] -ml-1 shrink-0 z-10" />

            {/* Dashed line if currently in progress today */}
            {s.isInProgress ? (
              <span className="absolute inset-0 border-t-2 border-dashed border-[#52B35B]" />
            ) : (
              /* Coral/Red end dot */
              <span className="h-2 w-2 rounded-full bg-[#E15B64] -mr-1 shrink-0 z-10" />
            )}
          </div>
        );
      })}
    </>
  );
}
