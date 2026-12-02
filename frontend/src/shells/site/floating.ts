// The new website look: when the floating WhatsApp button shows (pure, so tests/lib.test.mjs checks it).
// site_ui.ini whatsapp_after_px: after the visitor scrolls that far; 0 = always. An odd value (not a number,
// negative) counts as 0: the button is never lost because of a bad setting.
export function showWhatsApp(scrollY: number, afterPx: unknown): boolean {
  const after = typeof afterPx === 'number' && Number.isFinite(afterPx) && afterPx > 0 ? afterPx : 0;
  return after === 0 || (Number.isFinite(scrollY) && scrollY >= after);
}
