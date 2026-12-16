import type { Metadata } from 'next';
import { Space_Grotesk } from 'next/font/google';
import { ScreenTv } from '@/features/screen';

// The office TV. No portal frame and no login page: a TV connects with a pairing code (features/screen).
export const metadata: Metadata = { title: 'Office screen', robots: { index: false, follow: false } };

// The numbers' font on the TV (the mock-up's); part of Next, no extra package
const grotesk = Space_Grotesk({ subsets: ['latin'], weight: ['500', '600', '700'], variable: '--font-screen-num' });

export default function Page() {
  return (
    <div className={grotesk.variable}>
      <ScreenTv />
    </div>
  );
}
