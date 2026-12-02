// Contact: ways to reach the sales team from any page (WhatsApp button).
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (uiRestructUpdate.md, rule 2). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as WhatsAppButton } from './WhatsAppButton';
export * from './WhatsAppButton';
