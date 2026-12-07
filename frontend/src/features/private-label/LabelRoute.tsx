'use client';
// Private label: from enquiry to dispatch in four steps (label_route), as in the catalogue design (7 Dec 2026): numbered
// steps joined by a line; one step at a time is lit (gold line filling to the next), moving on every STEP_MS. With
// "reduce motion" nothing moves: every step reads the same.
import { useEffect, useState } from 'react';

const STEPS = [
  { t: 'Send your requirement', d: 'Share the product, pack size, volume and destination.' },
  { t: 'Get quote and samples', d: 'Review pricing, available formats and samples with sales.' },
  { t: 'Approve your pack', d: 'Confirm the packaging, artwork and specifications for your brand.' },
  { t: 'Production and dispatch', d: 'KJS India makes and packs your order in Hyderabad and prepares it for dispatch.' },
];
const STEP_MS = 2900;

export default function LabelRoute() {
  const [on, setOn] = useState(-1); // -1: none lit (the server's view, and "reduce motion")
  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    setOn(0);
    const t = setInterval(() => setOn((s) => (s + 1) % STEPS.length), STEP_MS);
    return () => clearInterval(t);
  }, []);
  return (
    <section aria-labelledby="label-route" className="rounded-[22px] bg-[#eef3fb] p-6 md:p-10 dark:bg-[#0e1727]">
      <p className="text-sm font-extrabold uppercase tracking-[0.16em] text-[#5b6b82] dark:text-[#a9b7cc]">Private label</p>
      <h2 id="label-route" className="mt-2.5 text-[clamp(30px,5vw,60px)] font-extrabold leading-tight text-site-navy">From enquiry to dispatch.</h2>
      <ol className="mt-10 grid list-none gap-5 p-0 md:grid-cols-4">
        {STEPS.map((s, i) => {
          const lit = i === on, last = i === STEPS.length - 1;
          return (
            <li key={s.t} className="relative grid grid-cols-[46px_minmax(0,1fr)] gap-3 md:block">
              {/* the line to the next step (wide screens), gold while this step is lit */}
              {!last && <span aria-hidden="true" className="absolute left-[52px] right-[-14px] top-[19px] hidden h-2 rounded-full bg-[#d9770638] md:block" />}
              {!last && lit && <span aria-hidden="true" className="site-route-fill absolute left-[52px] right-[-14px] top-[19px] hidden h-2 rounded-full bg-gradient-to-r from-[#fbbf24] to-[#f59e0b] shadow-[0_0_12px_#f59e0bb0] md:block" />}
              <b className="relative z-[1] grid h-[46px] w-[46px] place-items-center rounded-full border-2 border-[#d97706] bg-[#0f172a] text-white dark:bg-[#0a101c] dark:text-[#f2c14e]">{String(i + 1).padStart(2, '0')}</b>
              <div className={`rounded-xl border p-2.5 transition-colors duration-500 md:mt-2 ${lit ? 'border-[#eac38f] bg-[#fffbeb] dark:border-[#7d6320] dark:bg-[#2a2212]' : 'border-transparent'}`}>
                <h3 className={`mb-1.5 text-[22px] font-extrabold ${lit ? 'text-[#92400e] dark:text-[#f2c14e]' : 'text-site-navy'}`}>{s.t}</h3>
                <p className="text-base text-site-muted">{s.d}</p>
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
