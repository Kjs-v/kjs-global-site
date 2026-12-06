'use client';
// Auto Mailing: staff send bulk emails from their own @kjsindia.com Gmail. The screens are the feature folder
// features/mailing (a copy of the KJS Mailing app's frontend); its backend is a separate app on the same
// server, reached through /api/mail/* (host nginx; next.config.mjs in dev). Plan: docs/tempS.md "Auto Mailing".
// portalEmail: if Mailing is still signed in as somebody else (shared PC), it signs out at once.
import MailApp from '@/features/mailing/MailApp';
import { useMe } from '@/shared/lib/me';

export default function MailingPage() {
  const me = useMe();
  return <MailApp portalEmail={me?.email ?? null} />;
}
