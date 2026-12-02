// Copy text to the clipboard (the contact footer's "Copy address" / "Copy phone"). Where the browser blocks the
// clipboard (an old browser, a page not on https), it selects a hidden copy and asks the browser to copy that;
// keyboard focus goes back to where it was. Returns whether it worked. Pure enough to test (tests/lib.test.mjs).
export async function copyText(text: string): Promise<boolean> {
  try {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // blocked: try the old way below
  }
  if (typeof document === 'undefined') return false;
  const before = document.activeElement as HTMLElement | null;
  const area = document.createElement('textarea');
  try {
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    return document.execCommand('copy');
  } catch {
    return false;
  } finally {
    area.remove();
    before?.focus?.(); // a keyboard user stays on the button they pressed
  }
}
