// Website insights: the tracker settings for the public pages.

import { serverGet } from '@/shared/lib/api';
import type { InsightsConfig, PublicConfig } from '@/shared/lib/api';

/** The website's visitor tracker settings. null (API down or older API) = no tracking. */
export async function insightsConfig(): Promise<InsightsConfig | null> {
  const c = await serverGet<PublicConfig>('/public/config').catch(() => null);
  return c?.insights ?? null;
}
