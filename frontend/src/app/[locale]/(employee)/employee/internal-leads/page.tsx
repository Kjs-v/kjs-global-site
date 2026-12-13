// Moved (13 Dec 2026): every lead list is one page now, the Leads page. Old links and bookmarks land there.
import { redirect } from 'next/navigation';

export default function Moved() {
  redirect('/employee/leads?source=internal');
}
