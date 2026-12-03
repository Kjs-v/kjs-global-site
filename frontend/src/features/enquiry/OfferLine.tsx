// The new home page's offer line (offer_line): "Planning a bulk order?" with the quote button.
import Container from '@/shared/ui/site/Container';
import { buttonClass } from '@/shared/ui/site/Button';
import EnquiryButton from './EnquiryButton';

export default function OfferLine() {
  return (
    <section className="py-12" aria-labelledby="offer-line">
      <Container>
        <div className="flex flex-col items-start justify-between gap-4 rounded-site bg-site-navy p-6 text-site-bg shadow-site md:flex-row md:items-center md:p-8">
          <div>
            <h2 id="offer-line" className="text-2xl font-bold">Planning a bulk order?</h2>
            <p className="mt-1 opacity-80">Tell us the product, pack and volume. Our sales team replies within one working day.</p>
          </div>
          <EnquiryButton label="Get a quote" source="quote" title="Get a quote" className={buttonClass('accent', 'lg')} />
        </div>
      </Container>
    </section>
  );
}
