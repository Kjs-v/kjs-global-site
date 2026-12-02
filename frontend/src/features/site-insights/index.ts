// Website insights: the visitor tracker on the public pages and the Website insights report.
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (uiRestructUpdate.md, rule 2). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as SiteTracker } from './SiteTracker';
export { default as TrackView } from './TrackView';
export { default as WebsiteInsights } from './WebsiteInsights';
export * from './api';
