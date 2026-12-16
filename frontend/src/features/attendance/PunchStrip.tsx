'use client';
// The attendance page's action strip: check-out notes, the shift, the break button or note, and the big punch
// button with the live clock (moved from the page as is).
import type { Me } from '@/shared/lib/api';
import { canStartBreak } from '@/features/breaks/breaks';
import { BreakTimer } from '@/features/breaks/BreakTimer';
import { canStartMeeting } from '@/features/meetings/meetings';
import { MeetingButton } from '@/features/meetings/MeetingButton';
import type { Today } from './api';

export default function PunchStrip({
  me,
  todayData,
  notes,
  setNotes,
  isCheckedIn,
  isOnLeave,
  busy,
  liveClock,
  handlePunch,
  handleBreak,
  onMeeting,
  setMsg,
}: {
  me: Me;
  todayData: Today | null;
  notes: string;
  setNotes: (notes: string) => void;
  isCheckedIn: boolean;
  isOnLeave: boolean;
  busy: boolean;
  liveClock: string;
  handlePunch: () => void;
  handleBreak: (path: 'start' | 'end') => void;
  onMeeting: (today: Today) => void;
  setMsg: (msg: { ok: boolean; text: string } | null) => void;
}) {
  return (
    <div className="flex items-center gap-3.5 border-b border-slate-200 px-6 py-2.5 bg-white shrink-0">
      {/* Notes Input */}
      <div className="flex-1 max-w-sm">
        <input
          type="text"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Add notes for check-out"
          disabled={!isCheckedIn}
          className="w-full rounded border border-slate-200 bg-white px-3.5 py-2 text-xs text-slate-700 placeholder:text-slate-400 focus:border-slate-300 focus:outline-none"
        />
      </div>

      {/* Shift Box with Coral Border matching reference */}
      <div className="rounded border border-[#E06D53] bg-white px-5 py-1 text-center shadow-2xs min-w-[7.5rem]">
        <p className="text-xs font-semibold text-slate-800 leading-tight">
          {todayData?.shift_name?.replace(' Shift', '') || 'General'}
        </p>
        <p className="text-[10px] text-slate-500 font-mono leading-tight mt-0.5">
          [ {todayData?.shift ? todayData.shift.replace('–', ' - ') : '09:30 - 18:30'} ]
        </p>
      </div>

      {!todayData?.on_break_since && (
        <MeetingButton<Today>
          meeting={todayData?.meeting}
          canStart={isCheckedIn && canStartMeeting(me)}
          busy={busy}
          onDone={onMeeting}
          setMsg={setMsg}
        />
      )}

      {todayData?.meeting ? null : todayData?.on_break_since ? (
        <button
          type="button"
          onClick={() => handleBreak('end')}
          disabled={busy}
          className="rounded border border-amber-300 bg-amber-50 px-3.5 py-1.5 text-xs font-semibold text-amber-800 shadow-2xs hover:bg-amber-100 disabled:opacity-60"
        >
          End break (<BreakTimer since={todayData.on_break_since} />)
        </button>
      ) : isCheckedIn && canStartBreak(me) ? (
        <button
          type="button"
          onClick={() => handleBreak('start')}
          disabled={busy}
          title="Press before you close your laptop"
          className="rounded border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 shadow-2xs hover:bg-slate-50 disabled:opacity-60"
        >
          ⏱ Break
        </button>
      ) : isCheckedIn ? (
        // The Break button is off for this person: laptop monitoring runs until check-out
        <p className="max-w-[12rem] text-[11px] leading-tight text-amber-800">
          Going on a break? Check out before closing your laptop, and check in when you return.
        </p>
      ) : todayData?.check_in && !isOnLeave && !canStartBreak(me) ? (
        <p className="max-w-[12rem] text-[11px] leading-tight text-amber-800">
          Back from a break? Check in again, or this time is not counted.
        </p>
      ) : null}

      {/* Prominent Punch Button with Live Clock matching reference */}
      {isOnLeave ? (
        <div
          className="min-w-[10.5rem] flex items-center justify-center gap-2.5 rounded px-4 py-2 bg-sky-50 border border-sky-300 text-sky-800 shadow-2xs select-none"
          title="You are on approved leave today"
        >
          <span className="flex h-7 w-7 items-center justify-center rounded-full bg-sky-100 border border-sky-300 text-sm">
            🏖️
          </span>
          <div className="text-left">
            <p className="text-xs font-bold leading-none">On Leave</p>
            <p className="text-[10px] text-sky-600 leading-tight mt-0.5">Approved</p>
          </div>
        </div>
      ) : (
        <button
          onClick={handlePunch}
          disabled={busy}
          className={`min-w-[10.5rem] flex items-center justify-center gap-2.5 rounded px-4 py-1.5 text-white shadow-2xs transition-all ${
            isCheckedIn
              ? 'bg-[#E05A47] hover:bg-[#D4473E]' // Coral / Red for Check-out
              : 'bg-[#27A862] hover:bg-[#218838]' // Emerald Green for Check-in
          }`}
        >
          <span className="flex h-7 w-7 items-center justify-center rounded-full border-2 border-white/80 text-sm">
            ⏱
          </span>
          <div className="text-left">
            <p className="text-xs font-bold leading-none">
              {isCheckedIn ? 'Check-out' : todayData?.check_in ? 'Check-in again' : 'Check-in'}
            </p>
            <p className="text-[10px] font-mono opacity-90 leading-tight mt-0.5">
              {liveClock || '12:00:00 pm'}
            </p>
          </div>
        </button>
      )}
    </div>
  );
}
