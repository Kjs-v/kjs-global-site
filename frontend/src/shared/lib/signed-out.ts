// What this browser forgets when the person is no longer logged in to the portal, however it happened: Log out, or a
// session that ran out (a 401 from /auth/me). One place, so no way out forgets a part (the half-filled forms above
// all: shared/lib/drafts.ts). The Mail page's Sign out only disconnects Gmail; the person stays logged in, so it is
// not one of these.
import { clearAllDrafts, draftStore } from './drafts';
import { forgetAccount } from './portal-session';

export function forgetLoggedOutPerson(): void {
  forgetAccount(); // the account remembered for the next page
  clearAllDrafts(draftStore()); // every draft in this browser, and tabs still open keep no more
}
