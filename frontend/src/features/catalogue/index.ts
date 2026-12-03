// Catalogue: categories, products, the product cards and lists, and this browser's product history.
// The front door of this feature: server files outside it import from here; browser files import the exact
// public file (frontend/CLAUDE.md item 6). Browser files ('use client') only expose their component, types and
// the names used outside the feature.
export { default as CardImage } from './CardImage';
export { CatalogueProvider } from './CatalogueContext';
export { default as CategoryGrid } from './CategoryGrid';
export { default as CategoryMenu } from './CategoryMenu';
export { default as CategoryTiles } from './CategoryTiles';
export { default as FeaturedRing } from './FeaturedRing';
export { default as HomeProductCard } from './HomeProductCard';
export { default as HomeSearch } from './HomeSearch';
export { default as OfferBadge } from './OfferBadge';
export { default as ProductCard } from './ProductCard';
export { default as ProductExplorer } from './ProductExplorer';
export { default as ProductIntro } from './ProductIntro';
export { default as ProductList } from './ProductList';
export { default as ProductTabs } from './ProductTabs';
export { default as RecommendedProducts } from './RecommendedProducts';
export { default as SiteProductCard } from './SiteProductCard';
export { default as TypeNav } from './TypeNav';
export * from './api';
export * from './catalogue';
export { rememberViewed } from './history';
export type * from './history';
export * from './shelves';
