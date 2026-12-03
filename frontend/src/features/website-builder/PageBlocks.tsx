// The new website look: a page is a list of sections (Admin > Website builder). PageBlocks shows a page's sections
// in the saved order, each from `blocks` (section name -> what to show). A section with no entry in `blocks` (the
// code dropped it, or a page doesn't offer it) is skipped, never an error; the server keeps the list sane.
import { Fragment, type ReactNode } from 'react';
import { siteLayout, type SiteLayout } from './api';
import { orderBlocks } from './order';

type Props = {
  page: string;
  blocks: Record<string, () => ReactNode>;
  layout?: SiteLayout;
  /** Shown when none of the sections switched on has a block on this page yet. Required, so a page can never
   *  render blank by forgetting it. */
  fallback: ReactNode;
};

export default async function PageBlocks({ page, blocks, layout, fallback }: Props) {
  const names = orderBlocks((layout ?? (await siteLayout()))[page], blocks);
  if (names.length === 0) return <>{fallback}</>;
  return <>{names.map((name) => <Fragment key={name}>{blocks[name]()}</Fragment>)}</>;
}
