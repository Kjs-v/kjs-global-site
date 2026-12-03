// Small shared state for the staff portal, in this browser tab only.
import type { Me } from './api';
import { pokeUpdates } from '@/shared/lib/updates';

// ----- The remembered account -----
// Admin and employee pages each have their own frame (PortalShell), so moving between them starts a new
// frame: with the account remembered, the page shows at once and the account is re-checked in the background.
// Filled and read only in the browser (the server never fills it, so it can't leak between visitors).
// Forgotten on log out, on "not logged in" (401), on a full reload, and whenever the login page opens or
// someone logs in: so a new person on the same tab never sees the previous person's name (PR #17 review).
let known: Me | null = null;
// Goes up on every forget. A "who am I" answer may only be remembered if nothing was forgotten since it
// was asked: a slow answer that arrives after a log out can't bring the old account back (PR #17 review).
let epoch = 0;

export const rememberedAccount = () => known;
/** Call before asking "who am I"; pass the result to rememberAccount() with the answer. */
export const accountEpoch = () => epoch;
export function rememberAccount(me: NonNullable<typeof known>, askedAt: number) {
  if (askedAt === epoch) known = me;
}
export function forgetAccount() {
  known = null;
  epoch++;
}

// ----- "Something was approved" -----
// Right after an approve / reject on this page, the portal checks for updates at once (shared/lib/updates.ts), so
// the sidebar's Approvals badge drops now, not at the next 30-second check (PR #17 review).
export function approvalsChanged() {
  pokeUpdates();
}
