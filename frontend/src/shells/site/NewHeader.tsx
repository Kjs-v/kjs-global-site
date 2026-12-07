// The website's header (the new look, D4; sizes from the catalogue design, 7 Dec 2026): logo, Explore Products, the
// ☀/☾ button, the staff login
// icon. No search box and no other links: Partners and Contact are in the footer only (uiRestructUpdate.md 6.4).
// It fits a phone as it is, so there is no separate phone menu.
import Image from 'next/image';
import Link from 'next/link';
import { Suspense } from 'react';
import NavigationProgress from '@/shared/ui/NavigationProgress';
import { asset } from '@/shared/lib/assets';
import { buttonClass } from '@/shared/ui/site/Button';
import ProgressBar from './ProgressBar';
import ThemeToggle from './ThemeToggle';

/** theme: the ☀/☾ button (site_ui.ini theme_toggle); null = no button */
export default function NewHeader({ theme = null }: { theme?: { followSystem: boolean } | null }) {
  return (
    <header className="sticky top-0 z-40 border-b border-site-line bg-site-bg/90 backdrop-blur">
      <div className="mx-auto flex h-16 w-full max-w-site sm:h-20 items-center justify-between gap-2 px-3 min-[380px]:px-4 sm:px-[4vw]">
        <Link href="/" className="flex shrink-0 items-center" aria-label="KJS India home">
          {/* Kjs-dark.png has dark letters (light theme); Kjs.png white letters (dark theme): only one is shown;
              both load early (small files), so the logo never appears late in either theme */}
          <Image src={asset('/images/kjs/logo/Kjs-dark.png')} alt="KJS India" width={140} height={36} priority className="h-7 w-auto min-[380px]:h-8 sm:h-10 dark:hidden" />
          <Image src={asset('/images/kjs/logo/Kjs.png')} alt="KJS India" width={140} height={36} priority className="hidden h-7 w-auto min-[380px]:h-8 sm:h-10 dark:block" />
        </Link>
        <div className="flex items-center gap-1 min-[380px]:gap-2">
          <Link href="/products" className={buttonClass('accent', 'md', 'sm:min-h-14 sm:px-8 sm:text-lg max-sm:!px-4')}>
            <span className="sm:hidden">Products</span>
            <span className="hidden sm:inline">Explore Products</span>
          </Link>
          {theme && <ThemeToggle followSystem={theme.followSystem} className="border-site-line text-site-navy hover:border-site-gold hover:text-site-rust" />}
          <Link
            href="/employee/login"
            aria-label="Staff login"
            title="Staff login"
            className="flex h-11 w-11 items-center justify-center rounded-full text-site-muted hover:text-site-navy"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" />
            </svg>
          </Link>
        </div>
      </div>
      {/* The page-loading bar, as in today's header (globals.css .page-progress) */}
      <ProgressBar className="page-progress" />
      <Suspense fallback={null}>
        <NavigationProgress />
      </Suspense>
    </header>
  );
}
