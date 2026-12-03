// Private label: the 3D label demo (brand, colour, pack; send the idea) and the route from enquiry to dispatch.
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (frontend/CLAUDE.md item 6). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as LabelDemo } from './LabelDemo';
export { default as LabelDemo3D } from './LabelDemo3D';
export { default as LabelRoute } from './LabelRoute';
export * from './label-art';
