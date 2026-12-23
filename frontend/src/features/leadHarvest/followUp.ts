// The follow-up box on the lead page: what leaving it should save.

/** The time to save (ISO), or null when there is nothing to save. The browser gives "" while a date is half typed, and
 * a year like 0020 while "2027" is being typed: neither is a choice, so they never change (or clear) the saved time. */
export function pickedFollowUp(value: string): string | null {
  const at = value ? new Date(value) : null;
  return at && !isNaN(at.getTime()) && at.getFullYear() >= 2000 ? at.toISOString() : null;
}
