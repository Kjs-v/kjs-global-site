// Small shared bits for portal screens. Status colours always come with a text label.
import { Icon, type IconName } from '@/shared/ui/icons';
import './tokens.css'; // the kit's portal-* colours, wherever a part of it is used

const PILL: Record<string, string> = {
  present: 'bg-emerald-100 text-emerald-800', late: 'bg-emerald-100 text-emerald-800', absent: 'bg-red-100 text-red-700',
  leave: 'bg-sky-100 text-sky-800', half_day: 'bg-amber-100 text-amber-800', holiday: 'bg-violet-100 text-violet-800', off: 'bg-slate-100 text-slate-500',
  not_joined: 'bg-slate-100 text-slate-400',
  upcoming: 'bg-white text-slate-400 ring-1 ring-slate-200', pending: 'bg-amber-100 text-amber-800',
  approved: 'bg-emerald-100 text-emerald-800', rejected: 'bg-red-100 text-red-700',
  casual: 'bg-blue-100 text-blue-800', sick: 'bg-rose-100 text-rose-800', earned: 'bg-amber-100 text-amber-800', unpaid: 'bg-slate-200 text-slate-700',
  new: 'bg-amber-100 text-amber-800', contacted: 'bg-sky-100 text-sky-800', closed: 'bg-slate-200 text-slate-700',
  ok: 'bg-emerald-100 text-emerald-800', due_soon: 'bg-amber-100 text-amber-800', overdue: 'bg-red-100 text-red-700',
  todo: 'bg-slate-100 text-slate-700', doing: 'bg-sky-100 text-sky-800', done: 'bg-emerald-100 text-emerald-800',
  active: 'bg-emerald-100 text-emerald-800', at_risk: 'bg-amber-100 text-amber-800', late_board: 'bg-red-100 text-red-700',
};

export function Pill({ value, label }: { value: string; label?: string }) {
  return (
    <span className={`inline-block rounded px-2 py-0.5 text-xs font-semibold capitalize ${PILL[value] ?? 'bg-slate-100 text-slate-700'}`}>
      {label ?? value.replace(/_/g, ' ')}
    </span>
  );
}

export function PageTitle({ title, sub, children }: { title: string; sub?: string; children?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        {/* New look (config/portal.ini new_look): the heading font, navy, a little larger */}
        <h1 className="text-2xl font-bold newlook:font-display newlook:text-[28px] newlook:font-extrabold newlook:tracking-tight newlook:text-portal-ink">{title}</h1>
        {sub && <p className="text-sm text-slate-500 newlook:mt-1 newlook:text-[15px] newlook:text-portal-muted">{sub}</p>}
      </div>
      {children}
    </div>
  );
}

/** "Mon 26 Oct" from "2026-10-26" (date only, no time zone shift). */
export function fmtDay(iso: string, withYear = false) {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-IN', {
    weekday: 'short', day: 'numeric', month: 'short', ...(withYear ? { year: 'numeric' } : {}), timeZone: 'UTC',
  });
}

/** IST date-time for a UTC timestamp from the API. */
export function fmtIST(iso: string) {
  return new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' });
}

export function todayIST() {
  return new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' }); // YYYY-MM-DD
}

export function addDays(iso: string, n: number) {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10);
}

export { Msg } from './Msg';

/** A friendly "nothing here" box: an icon, a short title and one line of help (instead of a bare grey
 * sentence). `tone="done"` = a good thing (nothing waiting): green tick. */
export function EmptyState({ title, text, icon = 'inbox', tone = 'plain' }: {
  title: string; text?: string; icon?: IconName; tone?: 'plain' | 'done';
}) {
  return (
    <div className="card flex flex-col items-center gap-2 px-4 py-8 text-center animate-in fade-in duration-300 motion-reduce:animate-none">
      <span className={`flex h-12 w-12 items-center justify-center rounded-full ${tone === 'done' ? 'bg-emerald-50 text-emerald-600' : 'bg-stone-100 text-stone-400'}`}>
        <Icon name={tone === 'done' ? 'check' : icon} className="h-6 w-6" />
      </span>
      <p className="font-semibold text-stone-800">{title}</p>
      {text && <p className="max-w-sm text-sm text-stone-500">{text}</p>}
    </div>
  );
}

// ---------- The new portal look's kit (mine.md plan, Phase 1) ----------
// Built for the new design (portal-* colours, shared/ui/tokens.css). Pages start using these in Phase 3; the old
// .btn / .card classes above stay until then. Light only.

type ButtonVariant = 'primary' | 'outline' | 'dark' | 'ghost' | 'danger' | 'destroy';
const BUTTON: Record<ButtonVariant, string> = {
  primary: 'border-[#e2a33a] bg-gradient-to-b from-portal-gold-2 to-portal-gold text-portal-ink shadow-[inset_0_1px_0_rgb(255_255_255/0.45),0_1px_2px_rgb(16_24_40/0.12)] hover:brightness-95',
  outline: 'border-slate-300 bg-white text-slate-700 shadow-portal hover:border-slate-400 hover:bg-slate-50',
  dark: 'border-transparent bg-portal-navy text-white shadow-portal hover:bg-slate-800',
  ghost: 'border-transparent bg-transparent text-portal-text hover:bg-slate-100 hover:text-portal-ink',
  danger: 'border-transparent bg-transparent text-red-700 hover:bg-red-50 hover:text-red-800', // Remove, Reject (asks next)
  destroy: 'border-transparent bg-red-700 text-white shadow-portal hover:bg-red-800', // the final yes: Delete for good
};

/** The classes of a new-look button, for a <Link> that looks like one (a link that goes somewhere stays a link). */
export function buttonClass(variant: ButtonVariant = 'outline', size: 'md' | 'sm' = 'md') {
  return `inline-flex items-center justify-center gap-2 rounded-[10px] border font-semibold transition motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-portal-gold/30 disabled:cursor-not-allowed disabled:opacity-50 ${size === 'sm' ? 'min-h-[34px] px-3 text-[13px]' : 'min-h-10 px-4 text-sm'} ${BUTTON[variant]}`;
}

/** A button in the new look. `primary` = the one main action on a screen (gold). */
export function Button({ variant = 'outline', size = 'md', className = '', type = 'button', ...rest }:
  React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant; size?: 'md' | 'sm' }) {
  return <button type={type} className={`${buttonClass(variant, size)} ${className}`} {...rest} />;
}

type ChipTone = 'ok' | 'warn' | 'bad' | 'info' | 'plain';
const CHIP: Record<ChipTone, string> = {
  ok: 'border-[#abefc6] bg-[#ecfdf3] text-[#067647]',
  warn: 'border-[#fedf89] bg-[#fffaeb] text-[#b54708]',
  bad: 'border-[#fecdca] bg-[#fef3f2] text-[#b42318]',
  info: 'border-[#c7d7fe] bg-[#eff4ff] text-[#3538cd]',
  plain: 'border-slate-200 bg-slate-100 text-slate-700',
};

/** A small status label. The coloured dot is decoration: the words always say the status. */
export function Chip({ tone = 'plain', children }: { tone?: ChipTone; children: React.ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-[7px] border px-2 py-0.5 text-xs font-semibold ${CHIP[tone]}`}>
      {tone !== 'plain' && <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-current" />}
      {children}
    </span>
  );
}

/** A white box with an optional heading row (title, one grey line, and a link or button on the right). */
export function Card({ title, sub, action, className = '', children }: {
  title?: string; sub?: string; action?: React.ReactNode; className?: string; children?: React.ReactNode;
}) {
  return (
    <section className={`rounded-2xl border border-portal-line bg-portal-card p-5 shadow-portal ${className}`}>
      {(title || action) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            {title && <h2 className="text-base font-bold text-portal-ink">{title}</h2>}
            {sub && <p className="mt-0.5 text-[13px] text-portal-muted">{sub}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

/** An on/off switch. `label` is read out by screen readers (and shown when `showLabel`). */
export function Switch({ checked, onChange, label, showLabel = false, disabled }: {
  checked: boolean; onChange: (on: boolean) => void; label: string; showLabel?: boolean; disabled?: boolean;
}) {
  return (
    <label className={`inline-flex items-center gap-2 ${disabled ? 'opacity-50' : 'cursor-pointer'}`}>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={showLabel ? undefined : label}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative h-6 w-10 shrink-0 rounded-full transition-colors motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-portal-gold/30 ${checked ? 'bg-portal-navy' : 'bg-slate-300'}`}
      >
        <span aria-hidden className={`absolute top-[3px] h-[18px] w-[18px] rounded-full shadow transition-all motion-reduce:transition-none ${checked ? 'left-[19px] bg-portal-gold-2' : 'left-[3px] bg-white'}`} />
      </button>
      {showLabel && <span className="text-sm text-portal-text">{label}</span>}
    </label>
  );
}

export type TabItem<K extends string> = { key: K; label: string; count?: number };

/** A row of tabs (an underline under the open one). On a phone the row scrolls sideways and the tabs never
 * squeeze (plan risk 13). Arrow keys move between tabs, like every tab row. `idBase`: give the content box
 * id={tabPanelId(idBase, key)} role="tabpanel", and each tab points to it. */
export const tabPanelId = (idBase: string, key: string) => `${idBase}-panel-${key}`;
export function Tabs<K extends string>({ items, value, onChange, label, idBase }: {
  items: TabItem<K>[]; value: K; onChange: (key: K) => void; label: string; idBase?: string;
}) {
  function onKey(e: React.KeyboardEvent<HTMLDivElement>) {
    if (!items.length) return;
    const i = items.findIndex((t) => t.key === value);
    const next = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? items.length - 1 : null;
    if (next === null) return;
    e.preventDefault();
    const j = (next + items.length) % items.length;
    onChange(items[j].key);
    e.currentTarget.querySelectorAll<HTMLElement>('[role="tab"]')[j]?.focus();
  }
  // The grey line is a shadow, not a border, and the focus ring is drawn inside: the scrolling row would cut both
  return (
    <div role="tablist" aria-label={label} onKeyDown={onKey}
      className="flex gap-6 overflow-x-auto shadow-[inset_0_-1px_0_rgb(var(--portal-line))] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
      {items.map((t) => {
        const on = t.key === value;
        return (
          <button key={t.key} type="button" role="tab" aria-selected={on} tabIndex={on ? 0 : -1}
            id={idBase ? `${idBase}-tab-${t.key}` : undefined} aria-controls={idBase && on ? tabPanelId(idBase, t.key) : undefined}
            onClick={() => onChange(t.key)}
            className={`flex flex-none items-center gap-1.5 whitespace-nowrap border-b-2 px-1 py-2.5 text-sm font-semibold transition-colors motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-portal-gold/40 ${on ? 'border-portal-gold text-portal-ink' : 'border-transparent text-portal-muted hover:text-portal-ink'}`}>
            {t.label}
            {t.count !== undefined && <span className={`rounded-full px-1.5 text-[11px] ${on ? 'bg-portal-gold/20 text-portal-gold-text' : 'bg-slate-100 text-slate-600'}`}>{t.count}</span>}
          </button>
        );
      })}
    </div>
  );
}

/** A small set of pill buttons where exactly one is picked ("Today | Week | Month"). */
export function Segmented<K extends string>({ options, value, onChange, label }: {
  options: { key: K; label: string }[]; value: K; onChange: (key: K) => void; label: string;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex max-w-full gap-0.5 overflow-x-auto rounded-[10px] bg-slate-100 p-[3px] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
      {options.map((o) => (
        <button key={o.key} type="button" aria-pressed={o.key === value} onClick={() => onChange(o.key)}
          className={`min-h-8 flex-none whitespace-nowrap rounded-lg px-3 text-sm font-medium transition motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-portal-gold/40 ${o.key === value ? 'bg-white text-portal-ink shadow-portal' : 'text-portal-text hover:text-portal-ink'}`}>
          {o.label}
        </button>
      ))}
    </div>
  );
}
