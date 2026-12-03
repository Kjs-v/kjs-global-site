// Private label: the configurator (choose a product, pack and quantity, then send an enquiry).
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (frontend/CLAUDE.md item 6). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as Configurator } from './Configurator';
export { default as LabelDemo } from './LabelDemo';
export { default as LabelRoute } from './LabelRoute';
export * from './label-art';
