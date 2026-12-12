// Auto-assign: buyer records given to staff in daily batches (My batches).

export type BuyerRecord = {
  id: number; category: string; company: string; contact_name: string; email: string; phone: string;
  country: string; website: string; notes: string; status: 'assigned' | 'done' | 'skipped' | 'new' | 'call_back';
  outcome: string; result: string; call_back_on: string | null; lead_id: number | null; done_at: string | null;
};
export type BatchInfo = { id: number; day: string; status: 'open' | 'done' | 'returned'; size: number; done: number; records: BuyerRecord[] };
/** A record to call back: `due` = its day has come. */
export type CallBack = BuyerRecord & { due: boolean };
