'use client';
// A link to your Profile (it has no menu link) from the account menu and the name card. The way back (?from=) is the
// page you are on with its ?query, read at the moment you click (an open panel, a filter or a tab comes back too).
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { profileHref } from '@/shared/lib/safe-url';

export default function ProfileLink({ className, onOpen, children }: {
  className?: string; onOpen?: () => void; children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  return (
    <Link href={profileHref(pathname)} className={className} onClick={(e) => {
      onOpen?.();
      // A plain click: with the full address (a middle-click / new tab keeps the href above, the path only)
      if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      router.push(profileHref(window.location.pathname + window.location.search));
    }}>
      {children}
    </Link>
  );
}
