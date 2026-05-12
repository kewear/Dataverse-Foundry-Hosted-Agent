"""Zava expense validation rules — R1 through R6.

The skill at ``skills/expense-rules/SKILL.md`` is the human-readable spec
for these rules; this module is the executable source of truth. The
hosted-agent pipeline imports :func:`validate_rows` and feeds its output
straight to the Dataverse ``$batch`` writer.

Why a module instead of prompt-generated code?
----------------------------------------------
Putting the rules in a prompt makes them non-deterministic — the agent
can paraphrase, drop edge cases, or invent new rule IDs. The skill
itself describes the pipeline as a "deterministic processor"; deterministic
code is the only way to honor that promise. The skill now instructs the
agent to **call** :func:`validate_rows` rather than re-implement R1-R6.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

import pandas as pd


# ---------------------------------------------------------------------------
# Thresholds (R2 / R3)
# ---------------------------------------------------------------------------

SMALL_AMOUNT_THRESHOLD = 75.0  # R2: receipt required at/above this amount
HIGH_AMOUNT_THRESHOLD = 1000.0  # R3: high amount that always needs a receipt


# ---------------------------------------------------------------------------
# Canonical category names. Anything not in this set that resolves via
# the category map is counted as an alias hit (``enriched_via_alias``).
# ---------------------------------------------------------------------------

CANONICAL_CATEGORY_NAMES: frozenset[str] = frozenset(
    {"travel", "meals", "software", "equipment", "office supplies", "training"}
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RuleViolation:
    """One rule firing on one row."""

    rule_id: str
    reason: str


@dataclass
class ValidationResult:
    """Aggregated output of :func:`validate_rows`."""

    valid_rows: list[dict[str, Any]]
    rejected_rows: list[dict[str, Any]]
    enriched_via_alias: int


def validate_rows(
    df: pd.DataFrame, category_map: Mapping[str, int]
) -> ValidationResult:
    """Validate a parsed expense DataFrame.

    Parameters
    ----------
    df:
        The parsed CSV as a pandas DataFrame. Column headers must match
        the contract documented in ``skills/expense-rules/SKILL.md``.
    category_map:
        Pre-loaded mapping of *case-folded, whitespace-collapsed* alias
        text to canonical category choice integer (built from the
        ``zava_categoryalias`` Dataverse table at pipeline startup).

    Returns
    -------
    ValidationResult
        ``valid_rows`` shaped for ``zava_expense``,
        ``rejected_rows`` shaped for ``zava_failedexpense``,
        ``enriched_via_alias`` is the count of rows whose category was
        resolved through a non-canonical alias (used for reporting).
    """
    duplicate_indices = _find_duplicate_indices(df)

    valid_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []
    enriched_via_alias = 0

    for idx, row in df.iterrows():
        violations: list[RuleViolation] = []
        needs_review = False
        review_reason = ""
        category_choice: int | None = None
        category_was_alias = False

        amount = _parse_amount(row.get("Amount"))
        currency = (row.get("Currency") or "USD").strip() or "USD"
        receipt_attached = _parse_bool(row.get("ReceiptAttached"))

        # R1 — Duplicate
        if idx in duplicate_indices:
            violations.append(
                RuleViolation(
                    "R1",
                    "duplicate of an earlier row with the same employee, "
                    "description, amount, and submitted date",
                )
            )

        # R4 — Zero / negative amount (check first; affects threshold rules)
        if amount is None or amount <= 0:
            violations.append(
                RuleViolation(
                    "R4", f"amount must be positive (got {amount!r})"
                )
            )
        else:
            # R2 — Missing receipt for >= small threshold
            if not receipt_attached and amount >= SMALL_AMOUNT_THRESHOLD:
                violations.append(
                    RuleViolation(
                        "R2",
                        f"receipt required for amounts at or above ${SMALL_AMOUNT_THRESHOLD:.0f}",
                    )
                )
            # R3 — High amount without receipt
            if not receipt_attached and amount > HIGH_AMOUNT_THRESHOLD:
                violations.append(
                    RuleViolation(
                        "R3",
                        f"high amount over ${HIGH_AMOUNT_THRESHOLD:.0f} requires a receipt",
                    )
                )

        # R5 — Unknown category
        raw_category = (row.get("Category") or "").strip()
        normalized = _normalize_category(raw_category)
        if not normalized:
            violations.append(RuleViolation("R5", "category is missing"))
        elif normalized not in category_map:
            violations.append(
                RuleViolation("R5", f"unknown category {raw_category!r}")
            )
        else:
            category_choice = category_map[normalized]
            if normalized not in CANONICAL_CATEGORY_NAMES:
                category_was_alias = True

        # R6 — Non-USD currency (accepted, but flagged)
        if currency.upper() != "USD":
            needs_review = True
            review_reason = "Non-USD currency"

        if violations:
            rejected_rows.append(_build_rejected_row(row, violations, amount, currency))
        else:
            if category_was_alias:
                enriched_via_alias += 1
            valid_rows.append(
                _build_valid_row(
                    row,
                    amount=amount,  # type: ignore[arg-type]
                    currency=currency,
                    receipt_attached=receipt_attached,
                    category_choice=category_choice,  # type: ignore[arg-type]
                    needs_review=needs_review,
                    review_reason=review_reason,
                )
            )

    return ValidationResult(
        valid_rows=valid_rows,
        rejected_rows=rejected_rows,
        enriched_via_alias=enriched_via_alias,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


_WHITESPACE_RE = re.compile(r"\s+")


def _normalize_category(value: str) -> str:
    """Case-fold, trim, and collapse internal whitespace.

    Matches the contract used to build ``category_map`` keys at pipeline
    startup so lookups are symmetric.
    """
    if not value:
        return ""
    return _WHITESPACE_RE.sub(" ", value.strip()).casefold()


def _parse_amount(value: Any) -> float | None:
    """Best-effort numeric parse — returns None for unparseable values."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and pd.isna(value):
            return None
        return float(value)
    text = str(value).strip().replace(",", "").replace("$", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


_TRUE_TOKENS = {"true", "yes", "y", "1", "t"}
_FALSE_TOKENS = {"false", "no", "n", "0", "f", ""}


def _parse_bool(value: Any) -> bool:
    """CSV booleans show up in every form imaginable. Normalize them."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return bool(value)
    text = str(value).strip().casefold()
    if text in _TRUE_TOKENS:
        return True
    if text in _FALSE_TOKENS:
        return False
    return False


def _find_duplicate_indices(df: pd.DataFrame) -> set:
    """Return the indices of rows that are duplicates of an earlier row."""
    if df.empty:
        return set()
    key_cols = ["EmployeeName", "Description", "Amount", "SubmittedDate"]
    present = [c for c in key_cols if c in df.columns]
    if len(present) < len(key_cols):
        return set()
    mask = df.duplicated(subset=present, keep="first")
    return set(df.index[mask].tolist())


def _normalize_date(value: Any) -> str:
    """Coerce a date-ish value to ``YYYY-MM-DD``. Returns "" on failure."""
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    text = str(value).strip()
    if not text:
        return ""
    try:
        parsed = pd.to_datetime(text, errors="coerce")
        if pd.isna(parsed):
            return text
        return parsed.strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return text


def _build_valid_row(
    row: pd.Series,
    *,
    amount: float,
    currency: str,
    receipt_attached: bool,
    category_choice: int,
    needs_review: bool,
    review_reason: str,
) -> dict[str, Any]:
    expense_id = _str(row.get("ExpenseID"))
    return {
        "zava_expenserefid": expense_id,
        "zava_name": expense_id,
        "zava_employeename": _str(row.get("EmployeeName")),
        "zava_department": _str(row.get("Department")),
        "zava_category": category_choice,
        "zava_description": _str(row.get("Description")),
        "zava_amount": amount,
        "zava_currency": currency,
        "zava_submitteddate": _normalize_date(row.get("SubmittedDate")),
        "zava_receiptattached": receipt_attached,
        "zava_managerapprover": _str(row.get("ManagerApprover")),
        "zava_needsreview": needs_review,
        "zava_reviewreason": review_reason,
    }


def _build_rejected_row(
    row: pd.Series,
    violations: Iterable[RuleViolation],
    amount: float | None,
    currency: str,
) -> dict[str, Any]:
    violations_list = list(violations)
    rule_ids = ",".join(v.rule_id for v in violations_list)
    reasons = "; ".join(f"{v.rule_id}: {v.reason}" for v in violations_list)
    expense_id = _str(row.get("ExpenseID"))
    return {
        "zava_originalexpenseid": expense_id,
        "zava_name": expense_id,
        "zava_employeename": _str(row.get("EmployeeName")),
        "zava_department": _str(row.get("Department")),
        "zava_category": _str(row.get("Category")),
        "zava_description": _str(row.get("Description")),
        "zava_amount": amount if amount is not None else 0.0,
        "zava_currency": currency,
        "zava_submitteddate": _normalize_date(row.get("SubmittedDate")),
        "zava_ruleviolated": rule_ids,
        "zava_rejectionreason": reasons,
    }


def _str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    return str(value).strip()
