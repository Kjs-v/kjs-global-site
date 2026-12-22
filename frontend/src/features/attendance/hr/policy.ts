// A leave policy: the form's values, its sentence, and the year it makes. No React here (tests/leave-policy.test.mjs).
// The server works out the real days (services/leave/schedule.py, closing.py); this only shows HR what a rule means.
import type { Policy } from './api';

export type Every = Policy['credit_every'];
export type Unused = Policy['unused'];
export type Rule = Omit<Policy, 'id' | 'leave_type_id' | 'effective_from'>;
/** The form. Numbers stay text while they are typed. `per`: is `days` for the whole year, or for each time? */
export type Draft = {
  effective_from: string; start: string; every: Every | ''; per: 'year' | 'time'; days: string; every_days: string; months: number[];
  timing: Policy['timing'] | ''; prorate: boolean; unused: Unused | ''; carry_limit: string; carry_months: string; encash_limit: string;
  advance: boolean; next_year: boolean;
};

export const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
export const EVERY: { key: Every; title: string; hint: string }[] = [
  { key: 'monthly', title: 'Every month', hint: '12 times a year' },
  { key: 'quarterly', title: 'Every 3 months', hint: '4 times a year' },
  { key: 'half_yearly', title: 'Every 6 months', hint: 'Twice a year' },
  { key: 'yearly', title: 'Once a year', hint: 'All at one time' },
  { key: 'days', title: 'Every so many days', hint: 'Like 1 day for every 20' },
  { key: 'custom', title: 'Months you pick', hint: 'Like March and September' },
];
export const UNUSED: { key: Unused; title: string; hint: string }[] = [
  { key: 'expire', title: 'They end', hint: 'Every year starts fresh' },
  { key: 'carry', title: 'They carry on', hint: 'Into the next year, with a limit if you like' },
  { key: 'encash', title: 'They are encashed', hint: 'Noted for payroll, with a limit if you like' },
  { key: 'mix', title: 'A mix', hint: 'Some carry on, some are encashed, the rest end' },
];
const STEP = { monthly: 1, quarterly: 3, half_yearly: 6, yearly: 12 } as const;
const round = (n: number) => Math.round(n * 100) / 100;
export const nDays = (n: number) => `${round(n)} ${round(n) === 1 ? 'day' : 'days'}`;
export const monthName = (start: number, i: number) => MONTHS[(start - 1 + i) % 12];

/** A new form: the last policy's values, except how many days: nothing is guessed. */
export function newDraft(last?: Policy): Draft {
  const text = (n: number | null | undefined) => (n == null ? '' : String(n));
  return {
    effective_from: '', start: text(last?.cycle_start_month), every: last?.credit_every ?? '', per: 'time', days: '', every_days: '',
    months: last?.credit_months ?? [], timing: last?.timing ?? '', prorate: last?.prorate ?? true, unused: last?.unused ?? '',
    carry_limit: text(last?.carry_limit), carry_months: text(last?.carry_expires_months), encash_limit: text(last?.encash_limit),
    advance: last?.allow_advance ?? false, next_year: last?.pay_next_year ?? true,
  };
}

/** How many times a year days come. */
export function times(d: Pick<Draft, 'every' | 'months' | 'every_days'>): number {
  if (!d.every) return 0;
  if (d.every === 'custom') return d.months.length;
  if (d.every === 'days') return Number(d.every_days) >= 1 ? Math.floor(365 / Number(d.every_days)) : 0;
  return 12 / STEP[d.every];
}

export const yearTotal = (d: Draft): number => round(d.per === 'year' && d.every !== 'days' ? Number(d.days) : Number(d.days) * times(d));

/** What is still missing in "how days come" and "what happens to unused days", in words; '' = the rule can be shown. */
export function missing(d: Draft): string {
  const bad = (v: string) => v !== '' && !(Number(v) >= 0);
  if (!d.every) return 'Pick how often days come.';
  if (d.days === '' || bad(d.days)) return 'Say how many days.';
  if (d.every === 'days' && !(Number.isInteger(Number(d.every_days)) && Number(d.every_days) >= 1 && Number(d.every_days) <= 365)) return 'Say for every how many days (1 to 365).';
  if (d.every === 'days' && !Number(d.days)) return 'Say how many days.';
  if (d.every === 'custom' && !d.months.length) return 'Pick at least one month.';
  if (yearTotal(d) > 999) return 'That is more than 999 days a year.';
  if (!d.timing) return 'Pick when the days come: at the start or at the end.';
  if (!d.start) return 'Pick the month the leave year starts in.';
  if (!d.unused) return 'Pick what happens to unused days.';
  if (d.unused === 'mix' && d.carry_limit === '') return 'Say how many days carry on at most.';
  if ([d.carry_limit, d.carry_months, d.encash_limit].some(bad)) return 'A limit can not be below 0.';
  return '';
}

/** The rule as the API wants it. Fields that don't belong to the choice made are left out. Only when missing() is ''. */
export function ruleOf(d: Draft): Rule {
  const num = (on: boolean, v: string) => (on && v !== '' ? Number(v) : null);
  const carries = d.unused === 'carry' || d.unused === 'mix';
  const byDays = d.every === 'days';
  return {
    entitlement: yearTotal(d), cycle_start_month: Number(d.start), credit_every: d.every as Every,
    credit_months: d.every === 'custom' ? [...d.months].sort((a, b) => a - b) : [],
    every_days: num(byDays, d.every_days), credit_days: num(byDays, d.days),
    timing: d.timing as Policy['timing'], prorate: d.prorate, unused: d.unused as Unused,
    carry_limit: num(carries, d.carry_limit), carry_expires_months: num(carries, d.carry_months) || null,
    encash_limit: num(d.unused === 'encash' || d.unused === 'mix', d.encash_limit),
    allow_advance: d.advance, pay_next_year: carries || d.next_year,
  };
}
/** What is sent: with "every so many days" the server works out the days a year itself. */
export function bodyOf(d: Draft) {
  const rule = ruleOf(d);
  return { ...rule, effective_from: d.effective_from, entitlement: d.every === 'days' ? null : rule.entitlement };
}

const list = (names: string[]) => (names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`);

/** How days come, in a few words: "1 day every month". */
export function comesText(p: Rule): string {
  if (p.credit_every === 'days') return `${nDays(p.credit_days ?? 0)} every ${p.every_days} days`;
  if (p.credit_every === 'custom') return `${nDays(p.entitlement)} a year, in ${list(p.credit_months.map((m) => MONTHS[m - 1]))}`;
  const each = (p.entitlement * STEP[p.credit_every]) / 12;
  const every = { monthly: 'every month', quarterly: 'every 3 months', half_yearly: 'every 6 months', yearly: 'once a year' }[p.credit_every];
  // 10 a year is not a round number a month: then the year is said, not 0.83
  return Math.abs(round(each) - each) < 1e-9 ? `${nDays(each)} ${every}` : `${nDays(p.entitlement)} a year, given ${every}`;
}

/** What happens to unused days, in a few words. */
export function unusedText(p: Rule): string {
  const carry = `${p.carry_limit == null ? 'all carry on' : `up to ${round(p.carry_limit)} carry on`}${p.carry_expires_months ? ` for ${p.carry_expires_months} ${p.carry_expires_months === 1 ? 'month' : 'months'}` : ''}`;
  const cash = p.encash_limit == null ? 'encashed' : `encashed up to ${round(p.encash_limit)}`;
  if (p.unused === 'expire') return 'unused days end with the year';
  if (p.unused === 'encash') return `unused days are ${cash}${p.encash_limit == null ? '' : ', the rest end'}`;
  if (p.unused === 'mix') return `of the unused days ${carry}, the others are ${cash}${p.encash_limit == null ? '' : ', the rest end'}`;
  return `of the unused days ${carry}${p.carry_limit == null ? '' : ', the rest end'}`;
}

/** The whole rule in words. */
export function policyText(p: Rule): string {
  const more = [
    p.credit_every === 'days' ? '' : p.prorate ? 'Someone who joins midway gets a share.' : 'Someone who joins midway gets that period in full.',
    p.allow_advance ? 'HR may give an advance.' : '', p.pay_next_year ? '' : 'Days that end never pay for leave in the next year.',
  ].filter(Boolean).join(' ');
  return `${comesText(p)}, at the ${p.timing === 'upfront' ? 'start' : 'end'}; ${unusedText(p)}. The leave year starts in ${MONTHS[p.cycle_start_month - 1]}. ${more}`.trim();
}

/** The days that come in each of the leave year's 12 months, for someone who is here all year. */
export function yearOf(p: Rule): number[] {
  const out = Array<number>(12).fill(0);
  if (p.credit_every === 'days') {
    const n = p.every_days ?? 0;
    for (let k = 0; n >= 1 && (k + 1) * n <= 365; k++) {
      const day = p.timing === 'upfront' ? k * n : (k + 1) * n - 1;
      const at = new Date(Date.UTC(2027, p.cycle_start_month - 1, 1 + day)).getUTCMonth() + 1; // no 29 February in it
      out[(at - p.cycle_start_month + 12) % 12] += p.credit_days ?? 0;
    }
    return out.map(round);
  }
  const at = p.credit_every === 'custom'
    ? p.credit_months.map((m) => (m - p.cycle_start_month + 12) % 12).sort((a, b) => a - b)
    : Array.from({ length: 12 / STEP[p.credit_every] }, (_, i) => i * STEP[p.credit_every as keyof typeof STEP] + (p.timing === 'upfront' ? 0 : STEP[p.credit_every as keyof typeof STEP] - 1));
  // The parts add up to the year, as on the server
  at.forEach((m, i) => { out[m] = round(round((p.entitlement * (i + 1)) / at.length) - round((p.entitlement * i) / at.length)); });
  return out;
}

/** Someone who used nothing: what becomes of the year's days. */
export function yearEnd(p: Rule): { carried: number; encashed: number; ended: number } {
  const all = p.entitlement;
  const carried = p.unused === 'carry' || p.unused === 'mix' ? Math.min(all, p.carry_limit ?? Infinity) : 0;
  const encashed = p.unused === 'encash' || p.unused === 'mix' ? Math.min(all - carried, p.encash_limit ?? Infinity) : 0;
  return { carried: round(carried), encashed: round(encashed), ended: round(all - carried - encashed) };
}
