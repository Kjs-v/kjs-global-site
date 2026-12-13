import PortalShell from '@/shells/portal/PortalShell';
import { portalThemeScript } from '@/shells/portal/theme';

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <>
      {/* Before anything paints: this person's light / dark choice, so a dark page never flashes white */}
      <script dangerouslySetInnerHTML={{ __html: portalThemeScript() }} />
      <PortalShell>{children}</PortalShell>
    </>
  );
}
