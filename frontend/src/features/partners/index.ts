// Partners: the partner application form, partner types, and the brand partner logo strip.
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (uiRestructUpdate.md, rule 2). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as PartnerForm } from './PartnerForm';
export { default as PartnerStrip } from './PartnerStrip';
export type * from './PartnerStrip';
export * from './api';
export * from './partners';
