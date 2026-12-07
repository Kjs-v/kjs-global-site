// Structured data (JSON-LD) helps Google show the company name, address and products correctly.
import { SITE } from '@/shared/lib/site';

export function JsonLd({ data }: { data: Record<string, unknown> }) {
  // JSON.stringify output is safe here; we escape "<" so no one can close the script tag.
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(data).replace(/</g, '\\u003c') }} />;
}

/** range: the categories shown, in words (features/catalogue/catalogue.ts rangeText). */
export const organizationLd = (range: string) => ({
  '@context': 'https://schema.org',
  '@type': 'Organization',
  name: 'KJS India Pvt. Ltd.',
  description: `Contract manufacturer and private-label partner for ${range}.`,
  foundingDate: String(SITE.since),
  email: SITE.email,
  telephone: SITE.phone,
  address: {
    '@type': 'PostalAddress',
    streetAddress: '13th Floor, Flat No. 1305, Gowra Fountainhead, H No 1-90/C/1, Sy No 83 & 84, Madhapur',
    addressLocality: 'Hyderabad',
    addressRegion: 'Telangana',
    postalCode: '500081',
    addressCountry: 'IN',
  },
});
