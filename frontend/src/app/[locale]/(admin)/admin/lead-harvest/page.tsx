// Lead finder (the lead platform inside the portal): every screen has its own page (/admin/lead-harvest/<screen>,
// one menu link each). The old single page and its bookmarks land on Prospects.
import { redirect } from 'next/navigation';

export default function LeadFinderStart() {
  redirect('/admin/lead-harvest/prospects');
}
