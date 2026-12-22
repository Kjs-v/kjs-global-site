// The fields that count towards the fewest a lead needs (leads.ini min_fields; the server checks the same nine).
// Files and Extra Info don't count.
const COUNTED = ['name', 'company', 'email', 'phone', 'country', 'buyer_type', 'category_slug', 'quantity', 'message'];

export const filledCount = (f: Record<string, string | undefined>): number =>
  COUNTED.filter((k) => (f[k] ?? '').trim()).length;
