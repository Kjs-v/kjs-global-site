// Private label: the configurator (choose a product, pack and quantity, then send an enquiry).
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (uiRestructUpdate.md, rule 2). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as Configurator } from './Configurator';
