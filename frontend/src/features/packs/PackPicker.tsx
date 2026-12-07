'use client';
// The product page's pack picker (pack_picker), as in the catalogue design (7 Dec 2026): "Choose your pack" with a big
// drawing per pack kind (one is always chosen: the first at the start, so the picture and the enquiry always agree),
// then the blends and bulk sizes (each only when the product has them; one clicked again is un-chosen), then "Minimum order": the chosen pack → the minimum order (a container when it says so), with "See
// your brand on a pack" (only when private label is offered) and "Get a quote" (the enquiry opens with the choices written in). All lists and the minimum
// order come from Admin > Products.
import Link from 'next/link';
import { useState } from 'react';
import EnquiryButton from '@/features/enquiry/EnquiryButton';
import { buttonClass } from '@/shared/ui/site/Button';
import PackArtSvg from './PackArt';
import { artFor, choiceMessage, type PackChoice } from './packs';

/** quote: the "Get a quote" button (features.ini gated_actions, like the page's enquiry section); off: no button */
type Props = {
  productSlug: string; productName: string; kinds: string[]; blends: string[]; bulkSizes: string[]; moq: string; quote: boolean;
  privateLabel: boolean; // "See your brand on a pack" only when the product is offered with the buyer's brand
};

const CARD = 'flex min-w-0 flex-col rounded-[20px] border border-site-line bg-site-card p-5 md:p-6';

function Chips({ legend, options, value, onPick }: { legend: string; options: string[]; value: string | null; onPick: (v: string | null) => void }) {
  if (options.length === 0) return null;
  return (
    <fieldset className="m-0 min-w-0 border-0 p-0">
      <legend className="mb-2 p-0 text-base font-bold text-site-navy">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((o) => (
          <button key={o} type="button" aria-pressed={value === o} onClick={() => onPick(value === o ? null : o)}
            className="min-h-11 rounded-full border border-site-line bg-site-card px-4 text-[15px] font-semibold text-site-navy hover:border-site-gold aria-pressed:border-site-accent aria-pressed:bg-site-accent aria-pressed:text-site-on-accent">
            {o}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

export default function PackPicker({ productSlug, productName, kinds, blends, bulkSizes, moq, quote, privateLabel }: Props) {
  // The first pack starts chosen (the design shows it in the minimum order picture): its button shows it, and the
  // enquiry says it, so what the visitor sees is what is sent
  const [c, setC] = useState<PackChoice>(() => ({ kind: kinds[0] ?? null }));
  const pick = (k: keyof PackChoice) => (v: string | null) => setC((x) => ({ ...x, [k]: v }));
  const message = choiceMessage(productName, c);
  const shownKind = c.kind ?? null;
  const order = (moq ?? '').trim();
  const container = /\bcontainers?\b/i.test(order);
  return (
    <section aria-labelledby="pack-picker" className="space-y-11">
      {kinds.length > 0 && (
        <div>
          <h2 id="pack-picker" className="text-[clamp(26px,2.7vw,38px)] font-extrabold text-site-navy">Choose your pack</h2>
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-[repeat(auto-fit,minmax(140px,1fr))]" role="group" aria-label="Pack">
            {kinds.map((k) => (
              <button key={k} type="button" aria-pressed={c.kind === k} onClick={() => pick('kind')(k)}
                className="grid justify-items-center gap-2 rounded-[18px] border border-site-line bg-site-card px-2.5 pb-4 pt-5 font-bold text-site-navy hover:border-site-gold aria-pressed:border-site-accent aria-pressed:shadow-[inset_0_0_0_2px_rgb(var(--site-accent))]">
                <PackArtSvg art={artFor(k)} />
                {k}
              </button>
            ))}
          </div>
        </div>
      )}
      {(blends.length > 0 || bulkSizes.length > 0) && (
        <div className="space-y-4">
          {kinds.length === 0 && <h2 id="pack-picker" className="text-[clamp(26px,2.7vw,38px)] font-extrabold text-site-navy">Choose your pack</h2>}
          <Chips legend="Blend" options={blends} value={c.blend ?? null} onPick={pick('blend')} />
          <Chips legend="Bulk size" options={bulkSizes} value={c.bulk ?? null} onPick={pick('bulk')} />
        </div>
      )}
      <div aria-live="polite">
        <h2 className="text-[clamp(26px,2.7vw,38px)] font-extrabold text-site-navy">Minimum order</h2>
        <div className={`mt-5 grid gap-3.5 ${shownKind ? 'md:grid-cols-[minmax(0,.75fr)_34px_minmax(0,2fr)]' : ''}`}>
          {shownKind && (
            <>
              <div className={CARD}>
                <h3 className="text-[22px] font-extrabold text-site-navy">{shownKind}</h3>
                <p className="mt-1 text-base text-site-muted">The pack you choose</p>
                <div className="grid flex-1 place-items-center pt-4 md:min-h-[250px]"><PackArtSvg art={artFor(shownKind)} className="h-[200px] w-[150px]" /></div>
              </div>
              <i aria-hidden="true" className="self-center justify-self-center text-3xl font-bold not-italic text-site-rust max-md:rotate-90">→</i>
            </>
          )}
          <div className={CARD}>
            <h3 className="text-[22px] font-extrabold text-site-navy">{order || 'Agreed with the quote'}</h3>
            <p className="mt-1 text-base text-site-muted">{order ? 'The smallest order we take' : 'It depends on the pack: we confirm it with the quote.'}</p>
            {container && <div className="grid flex-1 place-items-center pt-4 md:min-h-[250px]"><PackArtSvg art="cont" className="h-auto w-full max-w-[520px] [aspect-ratio:200/128]" /></div>}
          </div>
        </div>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-x-7 gap-y-4">
          <div>
            {order && <b className="block text-[clamp(21px,2.1vw,28px)] font-extrabold leading-tight text-site-navy">MOQ = {order}</b>}
            <p className="text-[15px] text-site-muted">{message || 'MOQ means minimum order quantity.'}</p>
          </div>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2.5">
            {privateLabel && <Link href="/private-label" className="font-bold text-site-navy no-underline hover:underline">See your brand on a pack</Link>}
            {quote && <EnquiryButton label="Get a quote ↗" source="quote" productSlug={productSlug} extraMessage={message} title={`${productName}: get a quote`} className={buttonClass('accent', 'md')} />}
          </div>
        </div>
      </div>
    </section>
  );
}
