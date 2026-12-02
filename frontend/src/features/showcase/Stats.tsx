// The new home page's numbers (stats): Admin > Website > Hero, stats part ("400+ tons per day", "Since 2020").
// None saved: the section isn't shown (no made-up numbers).
import Container from '@/shared/ui/site/Container';
import type { Stat } from './showcase';

export default function Stats({ stats }: { stats: Stat[] }) {
  if (stats.length === 0) return null;
  return (
    <section className="border-y border-site-line bg-site-card py-10" aria-label="KJS India in numbers">
      <Container>
        <dl className="grid gap-6 text-center sm:grid-cols-3">
          {stats.map((s, i) => (
            // by position: two numbers may share a label
            // The number reads first on screen; screen readers hear "label: number" (dt then dd)
            <div key={i} className="flex flex-col">
              <dt className="order-2 mt-1 text-sm text-site-muted">{s.label}</dt>
              <dd className="order-1 text-4xl font-extrabold text-site-navy">{s.number}</dd>
            </div>
          ))}
        </dl>
      </Container>
    </section>
  );
}
