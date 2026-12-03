'use client';
// The product page's pack picker (pack_picker): the pack kinds, blends and bulk sizes set in Admin > Products, as
// choices. "Get a quote" opens the enquiry form with the choices already written in. Each list shows only when the
// product has entries for it; a choice clicked again is un-chosen.
import { useState } from 'react';
import EnquiryButton from '@/features/enquiry/EnquiryButton';
import { buttonClass } from '@/shared/ui/site/Button';
import PackIconSvg from './PackIcons';
import { choiceMessage, iconFor, type PackChoice } from './packs';

/** quote: the "Get a quote" button (features.ini gated_actions, like the page's enquiry section); off: the choices only */
type Props = { productSlug: string; productName: string; kinds: string[]; blends: string[]; bulkSizes: string[]; quote: boolean };

function Choices({ legend, options, value, onPick, icons }: {
  legend: string; options: string[]; value: string | null; onPick: (v: string | null) => void; icons?: boolean;
}) {
  if (options.length === 0) return null;
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-bold text-site-navy">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((o) => {
          const on = value === o;
          return (
            <button
              key={o}
              type="button"
              aria-pressed={on}
              onClick={() => onPick(on ? null : o)}
              className={`flex min-h-11 items-center gap-2 rounded-site border px-3 py-2 text-sm font-semibold ${on ? 'border-site-navy bg-site-navy text-site-bg' : 'border-site-line bg-site-card text-site-navy hover:border-site-gold'}`}
            >
              {icons && <PackIconSvg icon={iconFor(o)} size={22} />}
              {o}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

export default function PackPicker({ productSlug, productName, kinds, blends, bulkSizes, quote }: Props) {
  const [c, setC] = useState<PackChoice>({});
  const pick = (k: keyof PackChoice) => (v: string | null) => setC((x) => ({ ...x, [k]: v }));
  const message = choiceMessage(productName, c);
  return (
    <section aria-labelledby="pack-picker" className="space-y-5 rounded-site border border-site-line bg-site-card p-5 md:p-6">
      <h2 id="pack-picker" className="text-2xl font-bold text-site-navy">Choose your pack</h2>
      <Choices legend="Pack" options={kinds} value={c.kind ?? null} onPick={pick('kind')} icons />
      <Choices legend="Blend" options={blends} value={c.blend ?? null} onPick={pick('blend')} />
      <Choices legend="Bulk size" options={bulkSizes} value={c.bulk ?? null} onPick={pick('bulk')} />
      <div className="flex flex-wrap items-center gap-3 border-t border-site-line pt-4">
        <p className="flex-1 text-sm text-site-ink" aria-live="polite">{message || 'Pick what you need, or ask us for options.'}</p>
        {quote && <EnquiryButton label="Get a quote" source="quote" productSlug={productSlug} extraMessage={message} title={`${productName}: get a quote`} className={buttonClass('accent', 'md')} />}
      </div>
    </section>
  );
}
