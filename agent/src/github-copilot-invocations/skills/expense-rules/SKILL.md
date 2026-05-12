---
name: expense-rules
description: Human-readable specification for the R1-R6 expense validation rules. The executable source of truth lives in lib/rules.py — the agent must call validate_rows() rather than re-implementing these rules in generated code.
---

# Zava Expense Business Rules

This skill describes the business rules for validating expense rows.

> **The executable source of truth is `lib/rules.py`.** The agent must
> import and call `validate_rows(df, category_map)` from the pipeline
> script — it must **never** paraphrase or re-implement these rules in
> generated Python. Determinism (same input → same output → same
> reason strings) is a hard requirement, and that is only achievable
> if a single Python module owns the logic.

## Row shape

Each CSV row carries:
`ExpenseID, EmployeeName, Department, Category, Description, Amount,
Currency, SubmittedDate, ReceiptAttached, ManagerApprover`.

Apply every rule below. A row may trigger more than one rule —
`validate_rows` concatenates triggered rule IDs in `zava_ruleviolated`
and emits a single combined reason string in `zava_rejectionreason`.

## Rules

| ID | Rule | Action |
| --- | --- | --- |
| **R1 — Duplicate** | Two rows share the same `EmployeeName + Description + Amount + SubmittedDate` | Reject (only the first occurrence is kept as valid) |
| **R2 — Missing receipt** | `ReceiptAttached == false` AND `Amount >= 75` (USD) | Reject |
| **R3 — High amount no receipt** | `Amount > 1000` AND `ReceiptAttached == false` | Reject |
| **R4 — Zero / negative** | `Amount <= 0` (or unparseable) | Reject |
| **R5 — Unknown category** | `Category` does not map to a known choice value | Reject |
| **R6 — Non-USD currency** | `Currency != "USD"` | **Accept** but set `zava_needsreview = true` and `zava_reviewreason = "Non-USD currency"` |

Rows under $75 without a receipt are **valid** (below threshold).
R2 and R3 only fire when the amount is positive — R4 takes precedence
when the amount is zero or negative.

Thresholds live as module constants:
`lib.rules.SMALL_AMOUNT_THRESHOLD = 75.0`,
`lib.rules.HIGH_AMOUNT_THRESHOLD = 1000.0`.

## Category resolution (MCP lookup — no hardcoded map)

Category mapping lives in the Dataverse table **`zava_categoryalias`**.
Do **not** hardcode category names or choice integers in code.

### Preload step (once per pipeline run, before row validation)

Call the Dataverse MCP tool `read_query` with:

```sql
SELECT zava_aliastext, zava_canonicalcategory FROM zava_categoryalias
```

Build an in-memory lookup dictionary keyed on **case-folded, whitespace-
collapsed** alias text → choice integer. Example normalisation:
`"  Office  Supplies "` → `"office supplies"`, `"SW"` → `"sw"`.

This is the `category_map` argument to `validate_rows`.

**If the MCP lookup fails (auth error, timeout, empty result), fail the
entire run immediately.** Do not fall back to rejecting rows as R5 — that
would mask an infrastructure problem as a business-rule violation.

### Per-row resolution (performed inside `validate_rows`)

1. Normalize the incoming `Category` value (trim, collapse whitespace,
   case-fold). Do **not** title-case — that breaks acronyms like `SW`.
2. Look up the normalized value in the preloaded dictionary.
3. If found → use the corresponding choice integer.
4. If not found → reject the row with **R5 — Unknown category**.

### Enrichment tracking

`validate_rows` returns `enriched_via_alias`, the count of rows whose
category was resolved through a non-canonical alias. Canonical names
are: `travel`, `meals`, `software`, `equipment`, `office supplies`,
`training` (case-folded). Anything else that resolves through the map
counts as an alias hit. Use this number in the Teams summary.

## Output contract

`validate_rows` returns a `ValidationResult` dataclass:

- `valid_rows: list[dict]` — keys match `zava_expense` columns (see
  pipeline skill).
- `rejected_rows: list[dict]` — keys match `zava_failedexpense`.
  `zava_ruleviolated` is a comma-joined string (e.g. `"R2,R3"`).
  `zava_rejectionreason` is a human-readable concatenation
  (e.g. `"R2: receipt required for amounts at or above $75; R3: …"`).
- `enriched_via_alias: int` — count for reporting.

## CRITICAL reminders

- Dataverse table names are **singular**: `zava_expense`, `zava_failedexpense`.
- Web API entity set names are **plural**: `zava_expenses`, `zava_failedexpenses`.
- NEVER confuse them. Table = singular. API URL = plural.
- Do not invent new rule IDs. R1–R6 are the universe of rules.
- Do not paraphrase reason strings; `validate_rows` owns them.
