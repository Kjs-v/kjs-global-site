// Auto-assign: buyer records given to staff in daily batches (My batches).



// ---------- Auto-assign ----------
export type BuyerRecord = {
  id: number; category: string; company: string; contact_name: string; email: string; phone: string;
  country: string; website: string; notes: string; status: 'assigned' | 'done' | 'skipped' | 'new'; outcome: string; done_at: string | null;
};
export type BatchInfo = { id: number; day: string; status: 'open' | 'done'; size: number; done: number; records: BuyerRecord[] };
