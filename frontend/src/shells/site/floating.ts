// The new website look: when the floating WhatsApp button shows (pure, so tests/lib.test.mjs checks it).
// site_ui.ini whatsapp_after_px: after the visitor scrolls that far; 0 = always. An odd value (not a number,
// negative) counts as 0: the button is never lost because of a bad setting.
// maxScroll: how far this page can scroll at most. A page too short to reach afterPx shows it at once, or it
// would never show there. Unknown (not a number, negative): wait for the scroll as usual.
export function showWhatsApp(scrollY: number, afterPx: unknown, maxScroll?: number): boolean {
  const after = typeof afterPx === 'number' && Number.isFinite(afterPx) && afterPx > 0 ? afterPx : 0;
  if (after === 0) return true;
  if (typeof maxScroll === 'number' && Number.isFinite(maxScroll) && maxScroll >= 0 && maxScroll < after) return true;
  return Number.isFinite(scrollY) && scrollY >= after;
}
