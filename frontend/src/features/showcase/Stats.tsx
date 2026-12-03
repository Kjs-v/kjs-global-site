// The new home page's numbers (stats): Admin > Website > Hero, stats part ("400+ tons per day", "Since 2020").
// None saved: the section isn't shown (no made-up numbers).
import Container from '@/shared/ui/site/Container';
import { splitStat, type Stat } from './showcase';

// As in the design: the label on top over a thin line, then a big outlined number, its ending ("+") outlined in gold.
// Left-aligned, three to a row. The outline follows the theme's text colour, so it reads in light and dark.
const OUTLINE = '[-webkit-text-stroke:2px_rgb(var(--site-navy))]';
const GOLD = '[-webkit-text-stroke:2px_rgb(var(--site-accent))]';

export default function Stats({ stats }: { stats: Stat[] }) {
  if (stats.length === 0) return null;
  return (
    <section className="border-t border-site-line" aria-label="KJS India in numbers">
      <Container>
        <dl className="grid gap-10 pb-16 pt-12 sm:grid-cols-3">
          {stats.map((s, i) => {
            const { main, end } = splitStat(s.number);
            return (
              // by position: two numbers may share a label. Screen readers hear "label: number" (dt then dd)
              <div key={i} className="min-w-0">
                <dt className="mb-4 border-b border-site-line pb-4 text-[clamp(18px,1.4vw,24px)] font-medium leading-tight tracking-tight text-site-muted">{s.label}</dt>
                <dd className={`break-words font-[Arial,sans-serif] text-[clamp(64px,8vw,130px)] font-normal leading-none tabular-nums text-transparent ${OUTLINE}`}>
                  {main}{end && <span className={GOLD}>{end}</span>}
                </dd>
              </div>
            );
          })}
        </dl>
      </Container>
    </section>
  );
}
