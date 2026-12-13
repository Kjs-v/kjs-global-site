"""One list of outcomes for leads and imported records (plan C). The screens read it from GET /employee/outcomes,
so there is no second copy in the frontend.

- worked: something came of it (or will: call back). waste: never sent to anyone again, by anyone.
- Old leads closed with a value not in this list keep it (shown and counted as it is); new closes must use the list.
"""

OUTCOMES: list[dict] = [
    {"key": "quote_sent", "label": "Quote sent", "kind": "worked"},
    {"key": "sample_sent", "label": "Sample sent", "kind": "worked"},
    {"key": "order_won", "label": "Order won", "kind": "worked"},
    {"key": "call_back", "label": "Call back", "kind": "worked"},
    {"key": "no_reply", "label": "No reply", "kind": "worked"},
    {"key": "not_interested", "label": "Not interested", "kind": "waste"},
    {"key": "wrong_number", "label": "Wrong number", "kind": "waste"},
    {"key": "duplicate", "label": "Duplicate", "kind": "waste"},
    {"key": "spam", "label": "Spam", "kind": "waste"},
]
KEYS: frozenset[str] = frozenset(o["key"] for o in OUTCOMES)
WASTE: frozenset[str] = frozenset(o["key"] for o in OUTCOMES if o["kind"] == "waste")
