// The product page's minimum order steps (moq_flow): how an order goes, with this product's minimum order.
export default function MoqFlow({ moq }: { moq: string }) {
  const steps = [
    { title: 'Tell us your pack', text: 'The pack, blend and size you need, and how many.' },
    { title: 'Samples and quote', text: 'Our sales team replies within one working day with prices and samples.' },
    { title: 'Minimum order', text: moq.trim() ? `From ${moq.trim()}.` : 'Depends on the pack: we confirm it with the quote.' },
    { title: 'Production and dispatch', text: 'Made and packed in our Hyderabad factory.' },
  ];
  return (
    <section aria-labelledby="moq-flow" className="rounded-site bg-site-navy p-5 text-site-bg md:p-8">
        <h2 id="moq-flow" className="text-2xl font-bold">How ordering works</h2>
        <ol className="mt-5 grid list-none gap-4 p-0 sm:grid-cols-2 lg:grid-cols-4">
          {steps.map((s, i) => (
            <li key={s.title} className="rounded-site border border-site-bg/20 p-4">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-site-accent text-sm font-extrabold text-site-on-accent">{i + 1}</span>
              <h3 className="mt-3 font-semibold">{s.title}</h3>
              <p className="mt-1 text-sm opacity-80">{s.text}</p>
            </li>
          ))}
        </ol>
    </section>
  );
}
