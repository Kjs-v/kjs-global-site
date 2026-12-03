// Showcase: the new home page's sections (hero with client logos and the pack carousel, the numbers).
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (frontend/CLAUDE.md item 6). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as ClientPacksGrid } from './ClientPacksGrid';
export { default as HomeHero } from './HomeHero';
export { default as PackCarousel } from './PackCarousel';
export { default as Stats } from './Stats';
export * from './showcase';
