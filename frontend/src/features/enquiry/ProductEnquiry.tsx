// The new website look: the enquiry section of a product page (enquiry): a quote, a sample, or the price sheet.
import { buttonClass } from '@/shared/ui/site/Button';
import EnquiryButton from './EnquiryButton';

export default function ProductEnquiry({ productSlug, productName }: { productSlug: string; productName: string }) {
  return (
    <section aria-labelledby="product-enquiry" className="flex flex-col items-start justify-between gap-4 rounded-site border border-site-line bg-site-cream p-5 md:flex-row md:items-center md:p-6">
      <div>
        <h2 id="product-enquiry" className="text-2xl font-bold text-site-navy">Interested in {productName}?</h2>
        <p className="mt-1 text-site-ink">No online payment. Our sales team replies with a quote within one working day.</p>
      </div>
      <div className="flex flex-wrap gap-3">
        <EnquiryButton label="Get a quote" source="quote" productSlug={productSlug} title={`${productName}: get a quote`} className={buttonClass('accent', 'md')} />
        <EnquiryButton label="Request a sample" source="sample" productSlug={productSlug} title={`${productName}: request a sample`} className={buttonClass('ghost', 'md')} />
      </div>
    </section>
  );
}
