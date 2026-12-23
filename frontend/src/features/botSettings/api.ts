import { api } from '@/shared/lib/api';

export type BotUsageDay = { day: string; people: number; questions: number; failed: number; tokens: number };
export type BotValues = { ai_on: boolean; instructions: string; per_person: number | null; total: number | null };
export type BotSettings = BotValues & {
  version: number;
  defaults: { per_person: number; total: number };
  instructions_max: number;
  key_set: boolean;
  open_to: 'on' | 'admin' | 'off';
  model: string;
  usage: BotUsageDay[];
};

export const botApi = {
  settings: () => api<BotSettings>('/bot/settings'),
  save: (v: BotValues & { version: number }) => api<BotSettings>('/bot/settings', { method: 'PUT', body: v }),
};
