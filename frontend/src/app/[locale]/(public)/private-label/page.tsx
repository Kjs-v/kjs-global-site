// Private label (the new look, D8): the 3D label demo, the route from enquiry to dispatch, the enquiry.
// No price is shown until KJS gives price bands (backlog I3, A23).
import type { Metadata } from 'next';
import { LabelDemo, LabelRoute } from '@/features/private-label';
import { EnquiryButton } from '@/features/enquiry';
import { ProductTabs } from '@/features/catalogue';
import { PageBlocks, siteLayout } from '@/features/website-builder';
import Container from '@/shared/ui/site/Container';
import Eyebrow from '@/shared/ui/site/Eyebrow';
import { buttonClass } from '@/shared/ui/site/Button';

export const metadata: Metadata = {
  title: 'Private label',
  description: 'Your brand, our factory: private-label coffee, health drinks and confectionery in stick packs, sachets and pouches.',
};

/** The page (the new look, D8): the "private_label" sections in the Website builder's order. The
 *  old configurator went at go-live (D10); the 3D demo's "Send this idea" and the enquiry section ask. */
async function NewPrivateLabel() {
  const layout = await siteLayout();
  const enquiry = () => (
    <section aria-labelledby="pl-enquiry" className="flex flex-col items-start justify-between gap-4 rounded-site border border-site-line bg-site-cream p-5 md:flex-row md:items-center md:p-6">
      <div>
        <h2 id="pl-enquiry" className="text-2xl font-bold text-site-navy">Start your private label</h2>
        <p className="mt-1 text-site-ink">Tell us your product, pack, quantity and market. Our sales team replies within one working day.</p>
      </div>
      <EnquiryButton label="Start your private label" source="enquiry_form" title="Private label enquiry" className={buttonClass('accent', 'md')} />
    </section>
  );
  const blocks: Record<string, () => React.ReactNode> = {
    product_tabs: () => <ProductTabs active="private" />,
    label_demo: () => <LabelDemo />,
    label_route: () => <LabelRoute />,
    enquiry,
  };
  return (
    <Container className="space-y-10 py-12">
      <div className="max-w-3xl space-y-3">
        <Eyebrow>Private label</Eyebrow>
        <h1 className="text-4xl font-extrabold text-site-navy">Your brand, our factory</h1>
        <p className="text-lg text-site-ink">Made and packed under your label in Hyderabad.</p>
      </div>
      <PageBlocks page="private_label" layout={layout} blocks={blocks} fallback={enquiry()} />
    </Container>
  );
}

export default async function PrivateLabelPage() {
  return <NewPrivateLabel />;
}
