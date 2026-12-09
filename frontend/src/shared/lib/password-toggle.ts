// The show/hide password eye: what the box and its button show for "shown" or "hidden".
// Kept apart from the component so the test can check it without a browser.
import type { IconName } from '@/shared/ui/icons';

export function passwordView(shown: boolean): { type: 'text' | 'password'; label: string; icon: IconName } {
  return shown
    ? { type: 'text', label: 'Hide password', icon: 'eyeOff' }
    : { type: 'password', label: 'Show password', icon: 'eye' };
}
