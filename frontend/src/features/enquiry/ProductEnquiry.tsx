// The new website look: the enquiry section of a product page (enquiry): the same four actions as today's page
// (GatedActions: price sheet, spec sheet, sample, quote), in the new style. Shown only with features.ini
// gated_actions on, as today.
import { buttonClass } from '@/shared/ui/site/Button';
import EnquiryButton from './EnquiryButton';

const ACTIONS = [
  { source: 'price_sheet', label: 'Request price sheet' },
  { source: 'spec_pdf', label: 'Get spec sheet' },
  { source: 'sample', label: 'Request a sample' },
  { source: 'quote', label: 'Get a quote' },
] as const;

/** quote: false when the page has the pack picker, whose "Get a quote" sends the visitor's choices (one quote button) */
export default function ProductEnquiry({ productSlug, productName, quote = true }: { productSlug: string; productName: string; quote?: boolean }) {
  return (
    <section aria-labelledby="product-enquiry" className="flex flex-col items-start justify-between gap-4 rounded-site border border-site-line bg-site-cream p-5 md:flex-row md:items-center md:p-6">
      <div>
        <h2 id="product-enquiry" className="text-2xl font-bold text-site-navy">Interested in {productName}?</h2>
        <p className="mt-1 text-site-ink">No online payment. Our sales team replies with a quote within one working day.</p>
      </div>
      <div className="flex flex-wrap gap-3">
        {ACTIONS.filter((a) => quote || a.source !== 'quote').map((a, i) => (
          <EnquiryButton key={a.source} label={a.label} source={a.source} productSlug={productSlug}
            title={`${productName}: ${a.label.toLowerCase()}`} className={buttonClass(i === 0 ? 'accent' : 'ghost', 'md')} />
        ))}
      </div>
    </section>
  );
}
