// Private label: from enquiry to dispatch in four steps (label_route).
const STEPS = [
  { t: 'Tell us your product', d: 'Recipe, pack, quantity and target market.' },
  { t: 'Samples and recipe', d: 'Our R&D team prepares samples and adjusts the recipe with you.' },
  { t: 'Packaging and approvals', d: 'Your artwork on our packs; documents for your market.' },
  { t: 'Production and dispatch', d: 'Made, packed and shipped from Hyderabad.' },
];

export default function LabelRoute() {
  return (
    <section aria-labelledby="label-route" className="rounded-site bg-site-navy p-5 text-site-bg md:p-8">
      <h2 id="label-route" className="text-2xl font-bold">From enquiry to dispatch</h2>
      <ol className="mt-5 grid list-none gap-4 p-0 sm:grid-cols-2 lg:grid-cols-4">
        {STEPS.map((s, i) => (
          <li key={s.t} className="rounded-site border border-site-bg/20 p-4">
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-site-accent text-sm font-extrabold text-site-on-accent">{i + 1}</span>
            <h3 className="mt-3 font-semibold">{s.t}</h3>
            <p className="mt-1 text-sm opacity-80">{s.d}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}
