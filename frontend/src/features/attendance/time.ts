// Date maths for the attendance screens: plain functions, no React, so they can be tested on their own.

export type YearMonth = { year: number; month: number }; // month is 1-12

/** Moves `delta` months forward (or back when negative), crossing into the next or previous year when needed. */
export function shiftMonth({ year, month }: YearMonth, delta: number): YearMonth {
  const index = year * 12 + (month - 1) + delta;
  return { year: Math.floor(index / 12), month: (((index % 12) + 12) % 12) + 1 };
}
