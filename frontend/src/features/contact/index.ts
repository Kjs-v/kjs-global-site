// Contact: ways to reach the sales team from any page (WhatsApp button, the contact boxes with copy buttons).
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (frontend/CLAUDE.md item 6). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as ContactBoxes } from './ContactBoxes';
export { default as WhatsAppButton } from './WhatsAppButton';
export * from './WhatsAppButton';
