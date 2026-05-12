Call the **business rules tool** with the full parsed dataset. The tool will return a validation result for each record. Current rules include but are not limited to:
- **Duplicates**: Flag records that share the same employee, description, amount, and date as a prior record.
- **Missing receipt**: Flag records where `ReceiptAttached` is false **and** `Amount` is at or above the small-amount threshold (currently $75). Expenses below the threshold do not require a receipt.
- **High amount**: Flag records above the configured threshold (currently $1,000) that lack a receipt.
- **Zero/negative amount**: Flag records where `Amount` ≤ 0.
- **Unknown category**: Flag records whose `Category` does not match any known choice value.
- **Non-USD currency**: Flag records in a currency other than USD for review (do NOT reject them).

Category mapping:

┌─────────────────┬───────────┐
│ Value           │ Int       │
├─────────────────┼───────────┤
│ Travel          │ 100000000 │
├─────────────────┼───────────┤
│ Meals           │ 100000001 │
├─────────────────┼───────────┤
│ Software        │ 100000002 │
├─────────────────┼───────────┤
│ Equipment       │ 100000003 │
├─────────────────┼───────────┤
│ Office Supplies │ 100000004 │
├─────────────────┼───────────┤
│ Training        │ 100000005 │
