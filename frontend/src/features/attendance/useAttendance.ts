'use client';
// The attendance page's data: today, the week and month, leave, regularizations, shifts and holidays, plus
// punch in / out and breaks (moved from the page as is: same calls, same order).
import { useCallback, useEffect, useState } from 'react';
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { type Holiday, type LeaveRequest, type MonthView, type Regularization, type Shift, type Today, type Week } from './api';
import { getMondayIST } from './time';
import type { PageMsg } from './LeaveModal';

export function useAttendance() {
  const [todayData, setTodayData] = useState<Today | null>(null);
  const [notes, setNotes] = useState('');

  // Date range navigation (Week / Month) - Always aligned to Monday in IST
  const [weekStart, setWeekStart] = useState(() => getMondayIST());

  const [curMonth, setCurMonth] = useState(() => {
    const d = new Date();
    return { year: d.getFullYear(), month: d.getMonth() + 1 };
  });

  // Data states
  const [weekData, setWeekData] = useState<Week | null>(null);
  const [monthData, setMonthData] = useState<MonthView | null>(null);
  const [leaves, setLeaves] = useState<LeaveRequest[]>([]);
  const [regs, setRegs] = useState<Regularization[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [holidays, setHolidays] = useState<Holiday[]>([]);

  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<PageMsg>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null); // R40: show it with "Try again", never a silent blank

  const loadToday = useCallback(() => {
    api<Today>('/attendance/today').then(setTodayData).catch(setLoadErr);
  }, []);

  const loadWorkspace = useCallback(() => {
    setLoadErr(null);
    loadToday();
    api<Week>(`/attendance/week?start=${weekStart}`).then(setWeekData).catch(setLoadErr);
    api<MonthView>(`/attendance/month?year=${curMonth.year}&month=${curMonth.month}`).then(setMonthData).catch(setLoadErr);
    api<LeaveRequest[]>('/attendance/leaves').then(setLeaves).catch(setLoadErr);
    api<Regularization[]>('/attendance/regularizations').then(setRegs).catch(setLoadErr);
    api<Shift[]>('/attendance/shifts').then(setShifts).catch(setLoadErr);
    api<Holiday[]>('/attendance/holidays').then(setHolidays).catch(setLoadErr);
  }, [weekStart, curMonth, loadToday]);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  const isCheckedIn = Boolean(todayData?.is_checked_in ?? (todayData?.check_in && !todayData?.check_out));
  const isOnLeave = todayData?.status === 'leave';

  // Punch in / out - Employees can check-in and check-out multiple times throughout their shift
  async function handlePunch() {
    if (!todayData || isOnLeave) return;
    setBusy(true);
    setMsg(null);
    try {
      if (!isCheckedIn) {
        await api('/attendance/check-in', { method: 'POST' });
        setMsg({ ok: true, text: todayData.check_in ? 'Checked in again successfully!' : 'Checked in successfully!' });
      } else {
        await api('/attendance/check-out', { method: 'POST', body: { notes: notes.trim() || null } });
        setMsg({ ok: true, text: 'Checked out successfully!' });
        setNotes('');
      }
      loadWorkspace();
    } catch (e) {
      setMsg({ ok: false, text: errorText(e, 'Punch action failed.') });
    } finally {
      setBusy(false);
    }
  }

  // Start or end a break. Ending is offered whenever the server says "on a break", even with breaks switched off.
  async function handleBreak(path: 'start' | 'end') {
    setBusy(true);
    setMsg(null);
    try {
      setTodayData(await api<Today>(`/attendance/break/${path}`, { method: 'POST' }));
      setMsg({ ok: true, text: path === 'start' ? 'Break started. Press End break when you are back.' : 'Break ended.' });
      loadWorkspace(); // the break minutes in the lists too
    } catch (e) {
      setMsg({ ok: false, text: errorText(e, 'Could not save the break. Please try again.') });
      loadToday(); // another tab, or the server, may already have changed it
    } finally {
      setBusy(false);
    }
  }

  // The Meeting button saved a start or an end: its answer is the new "today"
  function handleMeeting(today: Today) {
    setTodayData(today);
    loadWorkspace();
  }

  return {
    todayData, notes, setNotes, weekStart, setWeekStart, curMonth, setCurMonth,
    weekData, monthData, leaves, regs, shifts, holidays,
    busy, msg, setMsg, loadErr, loadWorkspace,
    isCheckedIn, isOnLeave, handlePunch, handleBreak, handleMeeting,
  };
}
