import type { Metadata } from 'next';
import { EnquiryForm } from '@/features/enquiry';
import { siteUi, texts } from '@/shared/lib/api';
import { ContactBoxes } from '@/features/contact';
import Container from '@/shared/ui/site/Container';
import Eyebrow from '@/shared/ui/site/Eyebrow';
import { SITE } from '@/shared/lib/site';

export const metadata: Metadata = { title: 'Contact', description: 'Send KJS India an enquiry for contract manufacturing or private label.' };

export default async function ContactPage() {
  const [t, ui] = await Promise.all([texts(), siteUi()]);
  const intro = t['contact.intro'] ?? 'For brands, distributors, retailers and importers. Bulk and export orders.';
  if (ui.new_look) {
    // The new look (D9): the contact boxes with copy buttons, next to the enquiry form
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
  return (
    <div className="mx-auto grid max-w-7xl gap-10 px-4 py-12 md:grid-cols-5">
      <div className="space-y-4 md:col-span-2">
        <p className="eyebrow">Contact</p>
        <h1 className="text-3xl font-bold">Talk to our sales team</h1>
        <p className="text-slate-600">{intro}</p>
        <div className="card space-y-2 p-5 text-sm">
          <p><span className="font-semibold">Phone / WhatsApp:</span> {SITE.phone}</p>
          <p><span className="font-semibold">Email:</span> <a className="underline" href={`mailto:${SITE.email}`}>{SITE.email}</a></p>
          <p><span className="font-semibold">Factory:</span> {SITE.address}</p>
          <p className="text-slate-500">Working days: Monday to Saturday.</p>
        </div>
      </div>
      <div className="card p-6 md:col-span-3">
        <EnquiryForm title="Send an enquiry" />
      </div>
    </div>
  );
}
