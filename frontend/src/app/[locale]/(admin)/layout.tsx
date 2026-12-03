import PortalShell from '@/shells/portal/PortalShell';

export default function Layout({ children }: { children: React.ReactNode }) {
  return <PortalShell>{children}</PortalShell>;
}
