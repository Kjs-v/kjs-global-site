import type { Metadata } from 'next';
import { EnquiryForm } from '@/features/enquiry';
import { texts } from '@/shared/lib/api';
import { ContactBoxes } from '@/features/contact';
import Container from '@/shared/ui/site/Container';
import Eyebrow from '@/shared/ui/site/Eyebrow';

export const metadata: Metadata = { title: 'Contact', description: 'Send KJS India an enquiry for contract manufacturing or private label.' };

export default async function ContactPage() {
  const t = await texts();
  const intro = t['contact.intro'] ?? 'For brands, distributors, retailers and importers. Bulk and export orders.';
  // The contact boxes with copy buttons, next to the enquiry form
  return (
    <Container className="grid gap-10 py-12 md:grid-cols-5">
      <div className="space-y-4 md:col-span-2">
        <Eyebrow>Contact</Eyebrow>
        <h1 className="text-3xl font-extrabold text-site-navy md:text-4xl">Talk to our sales team</h1>
        <p className="text-site-ink">{intro}</p>
        <ContactBoxes wide={false} whatsapp />
        <p className="text-sm text-site-muted">Working days: Monday to Saturday.</p>
      </div>
      <div className="rounded-site border border-site-line bg-site-card p-6 shadow-site md:col-span-3">
        <EnquiryForm title="Send an enquiry" />
      </div>
    </Container>
  );
}
