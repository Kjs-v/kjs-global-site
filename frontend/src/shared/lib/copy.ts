// Copy text to the clipboard (the contact footer's "Copy address" / "Copy phone"). Where the browser blocks the
// clipboard (an old browser, a page not on https), it selects a hidden copy and asks the browser to copy that;
// keyboard focus goes back to where it was. Returns whether it worked. Pure enough to test (tests/site.test.mjs).
// Browsers allow the old way only during the click itself, so without a clipboard API it runs at once (no await
// first). When the clipboard API refuses, the old way is still tried (it may then be refused too: the button then
// shows the text to copy by hand).
export function copyText(text: string): Promise<boolean> {
  if (typeof navigator === 'undefined' || !navigator.clipboard?.writeText) return Promise.resolve(oldWay(text));
  try {
    return navigator.clipboard.writeText(text).then(() => true, () => oldWay(text));
  } catch {
    return Promise.resolve(oldWay(text)); // a browser that throws at once instead of refusing later
  }
}

function oldWay(text: string): boolean {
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
    area.setSelectionRange?.(0, text.length); // iPhone Safari: select() alone leaves a readonly field unselected
    return document.execCommand('copy');
  } catch {
    return false;
  } finally {
    area.remove();
    before?.focus?.(); // a keyboard user stays on the button they pressed
  }
}
