// Catalogue: categories, products, the product cards and lists, and this browser's product history.
// The front door of this feature: files outside it import from here (uiRestructUpdate.md, rule 2).
export { default as CardImage } from './CardImage';
export * from './CatalogueContext';
export { default as CategoryGrid } from './CategoryGrid';
export { default as CategoryMenu } from './CategoryMenu';
export { default as HomeProductCard } from './HomeProductCard';
export { default as HomeSearch } from './HomeSearch';
export { default as OfferBadge } from './OfferBadge';
export { default as ProductCard } from './ProductCard';
export { default as ProductExplorer } from './ProductExplorer';
export { default as RecommendedProducts } from './RecommendedProducts';
export * from './api';
export * from './catalogue';
// The product history is browser-only ('use client' in history.ts: it is one store with a React hook). Only
// what another feature needs is exported, so server code can't call it by mistake.
export { rememberViewed } from './history';
