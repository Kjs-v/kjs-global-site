// How long a confirmation ("Saved.") stays on screen: long enough to read it, then it goes away by itself.
// `seconds` = config/notifications.ini confirm_seconds (from /auth/me; the fallback here is for the login page).
const LONGEST_MS = 12_000;
const READ_MS_PER_LETTER = 80;

export const briefMs = (text: string, seconds = 5) => Math.max(seconds * 1000, Math.min(LONGEST_MS, text.length * READ_MS_PER_LETTER));
