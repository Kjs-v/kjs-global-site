// Auto Mailing: staff send bulk emails from their own @kjsindia.com Gmail. The screens are the feature folder
// features/mailing (a copy of the KJS Mailing app's frontend); its backend is a separate app on the same
// server, reached through /api/mail/* (host nginx; next.config.mjs in dev). Plan: docs/tempS.md "Auto Mailing".
import { MailApp } from '@/features/mailing';

export default function MailingPage() {
  return <MailApp />;
}
