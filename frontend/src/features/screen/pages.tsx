'use client';
// The TV's three pages, as agreed in the mock-up. A block the server sends as null (its part of the portal is
// switched off) is left out and the row closes up; nothing shows sample numbers.
import type { ReactNode } from 'react';
import type { SalesData, SupportData, TodayData } from './api';
import {
  ACCENT, AMBER, BarList, Card, DayBars, GREEN, Label, Meter, MUTED, Muted, Num, Ring, TRACK, cardBox, change,
  lineClass, minutes, styles,
} from './parts';

const SOURCES: Record<string, string> = {
  enquiry_form: 'Enquiry form',
  price_sheet: 'Price sheet',
  koko: 'Koko chat',
  internal: 'Added by staff',
};

function Row({ children, height, cols }: { children: ReactNode[]; height?: number; cols?: number }) {
  const shown = children.filter(Boolean);
  return (
    <div style={{ display: 'grid', gridTemplateColumns: `repeat(${cols ?? shown.length}, minmax(0, 1fr))`, gap: 26, height, flex: height ? undefined : 1, minHeight: 0 }}>
      {shown}
    </div>
  );
}

function Middle({ children }: { children: ReactNode }) {
  return <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0,1.45fr) minmax(0,1fr)', gap: 26, height: 420 }}>{children}</div>;
}

function Column({ children }: { children: ReactNode }) {
  return <div style={{ display: 'flex', flexDirection: 'column', gap: 26, minHeight: 0 }}>{children}</div>;
}

function Two({ a, b }: { a: [number | null | undefined, string, string?]; b: [number | null | undefined, string, string?] }) {
  return (
    <div style={{ display: 'flex', gap: 44, alignItems: 'baseline' }}>
      {[a, b].map(([v, name, color]) => (
        <div key={name} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <Num value={v} size={64} color={color} />
          <Muted color={color}>{name}</Muted>
        </div>
      ))}
    </div>
  );
}

const small: React.CSSProperties = { padding: '24px 30px', display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 10 };

// ---------- Today ----------

export function TodayPage({ d }: { d: TodayData }) {
  const p = d.people;
  const vs = change(d.leads.this_week, d.leads.last_week_same_days);
  return (
    <Column>
      {p && (
        <Row height={184}>
          <Card label="Checked in" style={cardBox}>
            <Label>Checked in</Label>
            <div style={{ display: 'flex', alignItems: 'baseline', gap: 12 }}>
              <Num value={p.in} size={80} />
              <span style={{ fontSize: 26, color: MUTED }}>of {p.staff}</span>
            </div>
            <Meter part={p.in} whole={p.staff} />
          </Card>
          {p.on_break !== null && (
            <Card label="On break" style={cardBox}>
              <Label>On break</Label>
              <Num value={p.on_break} size={80} />
              <Muted>{p.longest_break_minutes != null ? `Longest: ${minutes(p.longest_break_minutes)}` : 'Nobody right now'}</Muted>
            </Card>
          )}
          <Card label="On leave" style={cardBox}>
            <Label>On leave</Label>
            <Num value={p.on_leave} size={80} />
            <Muted>Today</Muted>
          </Card>
          <Card label="Not in yet" warn style={cardBox}>
            <Label color={AMBER}>Not in yet</Label>
            <Num value={p.not_in_yet + p.absent} size={80} color={AMBER} />
            <Muted>Shift starts {p.shift_start}</Muted>
          </Card>
        </Row>
      )}
      <Middle>
        <Card label="Leads" style={{ padding: '28px 32px', display: 'flex', flexDirection: 'column', gap: 18 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <Label>New leads today</Label>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 16 }}>
                <Num value={d.leads.today} size={88} />
                {vs && <span style={{ fontSize: 24, color: vs.up ? GREEN : AMBER, fontWeight: 600 }}>{vs.text} vs last week</span>}
              </div>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, textAlign: 'right' }}>
              <Muted>This week <b style={{ color: '#E8EEF8', fontSize: 26 }}>{d.leads.this_week}</b></Muted>
              <Muted>Last week <b style={{ color: '#E8EEF8', fontSize: 26 }}>{d.leads.last_week_same_days}</b></Muted>
            </div>
          </div>
          <DayBars values={d.leads.per_day} label={`New leads per day, last ${d.leads.per_day.length} days`} />
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 18, color: MUTED }}>
            <span>{d.leads.per_day.length} days ago</span>
            <span>Today</span>
          </div>
        </Card>
        {d.tickets ? (
          <Card label="Tickets" style={{ padding: '28px 32px', display: 'flex', flexDirection: 'column', gap: 22 }}>
            <Label>Tickets</Label>
            <div style={{ display: 'flex', gap: 30, alignItems: 'center' }}>
              <Ring percent={d.tickets.reply_on_time ?? null} size={170} label="First reply on time, last days" />
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <div style={{ fontSize: 24, fontWeight: 600 }}>First reply on time</div>
                <Muted>Recent days</Muted>
              </div>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0,1fr))', gap: 14 }}>
              {(
                [
                  [d.tickets.open, 'Open', undefined],
                  [d.tickets.late, 'Late', AMBER],
                  [d.tickets.due_today, 'Due today', undefined],
                  [d.tickets.closed_today, 'Closed today', GREEN],
                ] as [number, string, string | undefined][]
              ).map(([v, name, color]) => (
                <div key={name} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <Num value={v} size={52} color={color} />
                  <span style={{ fontSize: 18, color: color === AMBER ? AMBER : MUTED }}>{name}</span>
                </div>
              ))}
            </div>
          </Card>
        ) : (
          <Card label="Tasks" style={small}>
            <Label>Tasks</Label>
            <Two a={[d.tasks.due_today, 'Due today']} b={[d.tasks.overdue, 'Overdue', AMBER]} />
          </Card>
        )}
      </Middle>
      <Row>
        {d.website && (
          <Card label="Website visitors" style={small}>
            <Label>Website visitors</Label>
            <Num value={d.website.visitors_today} size={64} />
            <Muted>Today</Muted>
          </Card>
        )}
        {d.tickets && (
          <Card label="Tasks" style={small}>
            <Label>Tasks</Label>
            <Two a={[d.tasks.due_today, 'Due today']} b={[d.tasks.overdue, 'Overdue', AMBER]} />
          </Card>
        )}
        {d.tickets && (
          <Card label="New tickets" style={small}>
            <Label>New tickets</Label>
            <Num value={d.tickets.new_today} size={64} />
            <Muted>Raised today</Muted>
          </Card>
        )}
      </Row>
    </Column>
  );
}

// ---------- Sales ----------

function MonthChart({ running, days, target }: { running: number[]; days: number; target: number | null }) {
  const top = Math.max(1, target ?? 0, ...running) * 1.1;
  const x = (i: number) => (1000 * i) / Math.max(1, days - 1);
  const y = (v: number) => 300 - (300 * v) / top;
  const pts = running.map((v, i) => `${x(i)},${y(v)}`).join(' ');
  return (
    <svg width="100%" style={{ flex: 1, minHeight: 0, borderBottom: `2px solid ${TRACK}` }} viewBox="0 0 1000 300" preserveAspectRatio="none" role="img" aria-label="Leads this month, day by day">
      {target ? <line x1="0" y1="300" x2="1000" y2={y(target)} stroke="#4B5E84" strokeWidth="3" strokeDasharray="12 10" vectorEffect="non-scaling-stroke" /> : null}
      {running.length > 1 && (
        <>
          <polygon points={`0,300 ${pts} ${x(running.length - 1)},300`} fill={ACCENT} fillOpacity="0.14" />
          <polyline className={lineClass} points={pts} fill="none" stroke={ACCENT} strokeWidth="5" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
        </>
      )}
    </svg>
  );
}

export function SalesPage({ d, monthName }: { d: SalesData; monthName: string }) {
  const vsDay = d.leads.today - d.leads.yesterday;
  const funnelTop = Math.max(1, d.funnel[0]?.count ?? 0);
  return (
    <Column>
      <Row height={184}>
        <Card label="New today" style={cardBox}>
          <Label>New today</Label>
          <div style={{ display: 'flex', alignItems: 'baseline', gap: 12 }}>
            <Num value={d.leads.today} size={80} />
            {vsDay !== 0 && <span style={{ fontSize: 22, color: vsDay > 0 ? GREEN : AMBER, fontWeight: 600 }}>{vsDay > 0 ? '▲' : '▼'} {Math.abs(vsDay)}</span>}
          </div>
          <Muted>Yesterday: {d.leads.yesterday}</Muted>
        </Card>
        <Card label="This week" style={cardBox}>
          <Label>This week</Label>
          <Num value={d.leads.this_week} size={80} />
          <Muted>Same days last week: {d.leads.last_week_same_days}</Muted>
        </Card>
        <Card label="Waiting first reply" warn style={cardBox}>
          <Label color={AMBER}>Waiting first reply</Label>
          <Num value={d.waiting.count} size={80} color={AMBER} />
          <Muted>{d.waiting.oldest_minutes != null ? `Oldest: ${minutes(d.waiting.oldest_minutes)}` : 'All answered'}</Muted>
        </Card>
        <Card label="Won this month" style={cardBox}>
          <Label>Won this month</Label>
          <div style={{ display: 'flex', alignItems: 'baseline', gap: 12 }}>
            <Num value={d.won.count} size={80} />
            {d.won.target ? <span style={{ fontSize: 26, color: MUTED }}>of {d.won.target} goal</span> : null}
          </div>
          {d.won.target ? <Meter part={d.won.count} whole={d.won.target} /> : <Muted>Orders won</Muted>}
        </Card>
      </Row>
      <Middle>
        <Card label="Leads this month" style={{ padding: '28px 32px', display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <Label>Leads this month</Label>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 16 }}>
                <Num value={d.month.count} size={88} />
                {d.month.target ? <span style={{ fontSize: 24, color: MUTED }}>of {d.month.target} target</span> : null}
              </div>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10, alignItems: 'flex-end', fontSize: 20, color: MUTED }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: 10 }}><span style={{ width: 28, height: 4, borderRadius: 2, background: ACCENT }} />{monthName}</span>
              {d.month.target ? <span style={{ display: 'flex', alignItems: 'center', gap: 10 }}><span style={{ width: 28, borderTop: '3px dashed #4B5E84' }} />Target pace</span> : null}
              <span style={{ color: !d.month.target || d.month.on_pace_for >= d.month.target ? GREEN : AMBER, fontWeight: 600 }}>On pace for {d.month.on_pace_for}</span>
            </div>
          </div>
          <MonthChart running={d.month.running} days={d.month.days_in_month} target={d.month.target} />
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 18, color: MUTED }}>
            <span>1 {monthName.slice(0, 3)}</span>
            <span>Today</span>
            <span>{d.month.days_in_month} {monthName.slice(0, 3)}</span>
          </div>
        </Card>
        <Card label="Funnel this month" style={{ padding: '28px 32px', display: 'flex', flexDirection: 'column', gap: 22 }}>
          <Label>Funnel · this month</Label>
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
            {d.funnel.map((f, i) => (
              <div key={f.name} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
                  <span style={{ fontSize: 22 }}>{f.name}</span>
                  <span style={{ display: 'flex', alignItems: 'baseline', gap: 10 }}>
                    {i > 0 && d.funnel[0].count > 0 && <span style={{ fontSize: 18, color: MUTED }}>{Math.round((100 * f.count) / d.funnel[0].count)}%</span>}
                    <Num value={f.count} size={30} />
                  </span>
                </div>
                <Meter part={f.count} whole={funnelTop} height={16} color={i === d.funnel.length - 1 ? GREEN : ACCENT} />
              </div>
            ))}
          </div>
        </Card>
      </Middle>
      <Row>
        <Card label="Where leads came from" style={{ padding: '22px 30px', display: 'flex', flexDirection: 'column', gap: 12 }}>
          <Label>Where leads came from · week</Label>
          <BarList rows={d.sources.map((r) => ({ ...r, name: SOURCES[r.name] ?? r.name }))} empty="No leads this week yet" />
        </Card>
        <Card label="Top countries" style={{ padding: '22px 30px', display: 'flex', flexDirection: 'column', gap: 12 }}>
          <Label>Top countries · week</Label>
          <BarList rows={d.countries} empty="No leads this week yet" />
        </Card>
        {d.follow_ups && (
          <Card label="Follow-ups" style={small}>
            <Label>Follow-ups</Label>
            <Two a={[d.follow_ups.due_today, 'Due today']} b={[d.follow_ups.missed, 'Missed', AMBER]} />
          </Card>
        )}
      </Row>
    </Column>
  );
}

// ---------- Support ----------

const SEVERITY_COLOURS = ['#F87171', AMBER, ACCENT, '#64748B'];

export function SupportPage({ d }: { d: Exclude<SupportData, { off: true }> }) {
  const t = d.tickets;
  const totalSev = d.by_severity.reduce((n, x) => n + x.count, 0);
  const top = Math.max(1, ...d.opened, ...d.closed);
  const closed = d.closed.reduce((a, b) => a + b, 0);
  const opened = d.opened.reduce((a, b) => a + b, 0);
  const urgent = d.by_severity.filter((x) => x.p1).reduce((n, x) => n + x.count, 0);
  return (
    <Column>
      <Row height={184}>
        <Card label="Open" style={cardBox}>
          <Label>Open</Label>
          <Num value={t.open} size={80} />
          <Muted>{urgent ? `${urgent} urgent` : 'None urgent'}</Muted>
        </Card>
        <Card label="Late" warn style={cardBox}>
          <Label color={AMBER}>Late</Label>
          <Num value={t.late} size={80} color={AMBER} />
          <Muted>Past their time</Muted>
        </Card>
        <Card label="Due today" style={cardBox}>
          <Label>Due today</Label>
          <Num value={t.due_today} size={80} />
          <Muted>Still on time</Muted>
        </Card>
        <Card label="Closed today" style={cardBox}>
          <Label>Closed today</Label>
          <Num value={t.closed_today} size={80} color={GREEN} />
          <Muted>{t.new_today} new came in</Muted>
        </Card>
      </Row>
      <Middle>
        <Card label="Tickets opened and closed" style={{ padding: '28px 32px', display: 'flex', flexDirection: 'column', gap: 18 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <Label>Closed vs opened · {d.days.length} days</Label>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 16 }}>
                <Num value={closed} size={88} />
                <span style={{ fontSize: 24, color: MUTED }}>closed · {opened} opened</span>
              </div>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10, alignItems: 'flex-end', fontSize: 20, color: MUTED }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: 10 }}><span style={{ width: 16, height: 16, borderRadius: 4, background: ACCENT }} />Closed</span>
              <span style={{ display: 'flex', alignItems: 'center', gap: 10 }}><span style={{ width: 16, height: 16, borderRadius: 4, background: '#2A3B5E' }} />Opened</span>
            </div>
          </div>
          <div role="img" aria-label="Tickets closed and opened per day" style={{ flex: 1, minHeight: 0, display: 'flex', alignItems: 'flex-end', gap: 14, borderBottom: `2px solid ${TRACK}` }}>
            {d.days.map((day, i) => (
              <div key={day} style={{ flex: 1, height: '100%', display: 'flex', alignItems: 'flex-end', gap: 3 }}>
                {[
                  [d.closed[i], ACCENT],
                  [d.opened[i], '#2A3B5E'],
                ].map(([v, c], j) => (
                  <div key={j} className={styles.grow} style={{ animationDelay: `${i * 0.04}s`, flex: 1, height: `${Math.max(2, (90 * Number(v)) / top)}%`, borderRadius: '6px 6px 2px 2px', background: String(c) }} />
                ))}
              </div>
            ))}
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 18, color: MUTED }}>
            <span>{d.days.length} days ago</span>
            <span>Today</span>
          </div>
        </Card>
        <Card label="Time targets" style={{ padding: '28px 32px', display: 'flex', flexDirection: 'column', gap: 22 }}>
          <Label>On time · last {d.on_time_days} days</Label>
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'space-around' }}>
            {(
              [
                [d.reply_on_time, 'First reply on time', ACCENT],
                [d.solved_on_time, 'Solved in time', AMBER],
              ] as [number | null, string, string][]
            ).map(([pct, name, color]) => (
              <div key={name} style={{ display: 'flex', gap: 30, alignItems: 'center' }}>
                <Ring percent={pct} size={140} color={color} label={`${name}: ${pct ?? 'no tickets yet'}`} />
                <div style={{ fontSize: 24, fontWeight: 600 }}>{name}</div>
              </div>
            ))}
          </div>
        </Card>
      </Middle>
      <Row>
        <Card label="Open by urgency" style={{ padding: '22px 30px', display: 'flex', flexDirection: 'column', gap: 14 }}>
          <Label>Open by urgency</Label>
          <div aria-hidden="true" style={{ height: 22, borderRadius: 8, overflow: 'hidden', display: 'flex', gap: 3, background: totalSev ? undefined : TRACK }}>
            {d.by_severity.map((x, i) =>
              x.count ? <div key={x.name} style={{ width: `${(100 * x.count) / totalSev}%`, background: x.p1 ? '#F87171' : SEVERITY_COLOURS[Math.min(i, 3)] }} /> : null,
            )}
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: `repeat(${Math.max(1, d.by_severity.length)}, minmax(0,1fr))`, gap: 10 }}>
            {d.by_severity.map((x, i) => (
              <div key={x.name} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                <Num value={x.count} size={40} color={x.p1 ? '#F87171' : SEVERITY_COLOURS[Math.min(i, 3)]} />
                <span style={{ fontSize: 17, color: MUTED }}>{x.name}</span>
              </div>
            ))}
          </div>
        </Card>
        <Card label="About to miss its time" warn style={small}>
          <Label color={AMBER}>About to miss its time</Label>
          <div style={{ display: 'flex', gap: 18, alignItems: 'baseline' }}>
            <Num value={d.soon.count} size={64} color={AMBER} />
            <Muted>in the next {d.soon_hours} hours</Muted>
          </div>
          <Muted>{d.soon.next ? `Soonest: ${d.soon.next} in ${minutes(d.soon.minutes)}` : 'Nothing close'}</Muted>
        </Card>
        <Card label="Oldest open ticket" style={small}>
          <Label>Oldest open ticket</Label>
          <div style={{ display: 'flex', gap: 18, alignItems: 'baseline' }}>
            <Num value={d.oldest?.days ?? null} size={64} />
            <Muted>{d.oldest ? `days · ${d.oldest.number}` : 'No open tickets'}</Muted>
          </div>
        </Card>
      </Row>
    </Column>
  );
}
