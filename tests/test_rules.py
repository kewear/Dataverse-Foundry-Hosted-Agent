"""Tests for the R1–R6 expense validation rules."""
from __future__ import annotations

import pandas as pd
import pytest

from lib.rules import (
    CANONICAL_CATEGORY_NAMES,
    validate_rows,
    _normalize_category,
    _parse_amount,
    _parse_bool,
    _normalize_date,
)


# Mirrors the small canonical map seeded by scripts/create_category_alias.py.
CATEGORY_MAP = {
    "travel": 100000000,
    "t&e": 100000000,
    "meals": 100000001,
    "food": 100000001,
    "software": 100000002,
    "sw": 100000002,
    "equipment": 100000003,
    "hw": 100000003,
    "office supplies": 100000004,
    "os": 100000004,
    "training": 100000005,
    "l&d": 100000005,
}


def _row(**overrides):
    base = {
        "ExpenseID": "E1",
        "EmployeeName": "Alice",
        "Department": "Eng",
        "Category": "Travel",
        "Description": "Cab",
        "Amount": 50.00,
        "Currency": "USD",
        "SubmittedDate": "2026-01-15",
        "ReceiptAttached": True,
        "ManagerApprover": "Bob",
    }
    base.update(overrides)
    return base


def _df(*rows):
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


def test_clean_row_is_valid():
    df = _df(_row())
    result = validate_rows(df, CATEGORY_MAP)
    assert len(result.valid_rows) == 1
    assert len(result.rejected_rows) == 0
    assert result.enriched_via_alias == 0
    row = result.valid_rows[0]
    assert row["zava_category"] == 100000000
    assert row["zava_needsreview"] is False
    assert row["zava_amount"] == pytest.approx(50.00)


# ---------------------------------------------------------------------------
# R1 — Duplicate
# ---------------------------------------------------------------------------


def test_r1_duplicates_keep_first_reject_subsequent():
    df = _df(
        _row(ExpenseID="A", Amount=20),
        _row(ExpenseID="B", Amount=20),  # duplicate of A on (emp, desc, amt, date)
        _row(ExpenseID="C", Amount=20, Description="Different"),  # not a dup
    )
    result = validate_rows(df, CATEGORY_MAP)
    valid_ids = {r["zava_expenserefid"] for r in result.valid_rows}
    rejected_ids = {r["zava_originalexpenseid"] for r in result.rejected_rows}
    assert "A" in valid_ids and "C" in valid_ids
    assert "B" in rejected_ids
    rejected_b = [r for r in result.rejected_rows if r["zava_originalexpenseid"] == "B"][0]
    assert "R1" in rejected_b["zava_ruleviolated"]


# ---------------------------------------------------------------------------
# R2 — Missing receipt at/above $75
# ---------------------------------------------------------------------------


def test_r2_no_receipt_at_threshold_rejected():
    df = _df(_row(Amount=75, ReceiptAttached=False))
    result = validate_rows(df, CATEGORY_MAP)
    assert len(result.rejected_rows) == 1
    assert "R2" in result.rejected_rows[0]["zava_ruleviolated"]


def test_r2_no_receipt_below_threshold_valid():
    df = _df(_row(Amount=74.99, ReceiptAttached=False))
    result = validate_rows(df, CATEGORY_MAP)
    assert len(result.valid_rows) == 1
    assert len(result.rejected_rows) == 0


# ---------------------------------------------------------------------------
# R3 — High amount no receipt (also fires R2)
# ---------------------------------------------------------------------------


def test_r3_high_amount_no_receipt_fires_r2_and_r3():
    df = _df(_row(Amount=1500, ReceiptAttached=False))
    result = validate_rows(df, CATEGORY_MAP)
    assert len(result.rejected_rows) == 1
    rules = result.rejected_rows[0]["zava_ruleviolated"]
    assert "R2" in rules and "R3" in rules


def test_r3_high_amount_with_receipt_valid():
    df = _df(_row(Amount=1500, ReceiptAttached=True))
    result = validate_rows(df, CATEGORY_MAP)
    assert len(result.valid_rows) == 1


# ---------------------------------------------------------------------------
# R4 — Zero / negative
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("amount", [0, -1, -100.50])
def test_r4_zero_or_negative_rejected(amount):
    df = _df(_row(Amount=amount, ReceiptAttached=True))
    result = validate_rows(df, CATEGORY_MAP)
    assert len(result.rejected_rows) == 1
    assert "R4" in result.rejected_rows[0]["zava_ruleviolated"]


def test_r4_unparseable_amount_rejected():
    df = _df(_row(Amount="not-a-number", ReceiptAttached=True))
    result = validate_rows(df, CATEGORY_MAP)
    assert "R4" in result.rejected_rows[0]["zava_ruleviolated"]


# ---------------------------------------------------------------------------
# R5 — Unknown category
# ---------------------------------------------------------------------------


def test_r5_unknown_category_rejected():
    df = _df(_row(Category="WidgetBudget"))
    result = validate_rows(df, CATEGORY_MAP)
    assert "R5" in result.rejected_rows[0]["zava_ruleviolated"]


def test_r5_missing_category_rejected():
    df = _df(_row(Category=""))
    result = validate_rows(df, CATEGORY_MAP)
    assert "R5" in result.rejected_rows[0]["zava_ruleviolated"]


def test_alias_resolves_and_counts_enrichment():
    df = _df(_row(Category="SW"))
    result = validate_rows(df, CATEGORY_MAP)
    assert len(result.valid_rows) == 1
    assert result.valid_rows[0]["zava_category"] == 100000002
    assert result.enriched_via_alias == 1


def test_canonical_does_not_count_as_enrichment():
    df = _df(_row(Category="Travel"))
    result = validate_rows(df, CATEGORY_MAP)
    assert result.enriched_via_alias == 0


def test_category_normalization_is_case_and_whitespace_tolerant():
    df = _df(_row(Category="  office   Supplies  "))
    result = validate_rows(df, CATEGORY_MAP)
    assert len(result.valid_rows) == 1
    assert result.valid_rows[0]["zava_category"] == 100000004


# ---------------------------------------------------------------------------
# R6 — Non-USD currency
# ---------------------------------------------------------------------------


def test_r6_non_usd_accepted_with_review_flag():
    df = _df(_row(Currency="EUR"))
    result = validate_rows(df, CATEGORY_MAP)
    assert len(result.valid_rows) == 1
    assert len(result.rejected_rows) == 0
    valid = result.valid_rows[0]
    assert valid["zava_needsreview"] is True
    assert valid["zava_reviewreason"] == "Non-USD currency"


def test_r6_usd_no_flag():
    df = _df(_row(Currency="USD"))
    result = validate_rows(df, CATEGORY_MAP)
    assert result.valid_rows[0]["zava_needsreview"] is False
    assert result.valid_rows[0]["zava_reviewreason"] == ""


# ---------------------------------------------------------------------------
# Multi-rule combinations
# ---------------------------------------------------------------------------


def test_multiple_rules_accumulate_in_violation_string():
    df = _df(_row(Amount=-10, Category="WidgetBudget", ReceiptAttached=False))
    result = validate_rows(df, CATEGORY_MAP)
    rules = result.rejected_rows[0]["zava_ruleviolated"]
    # R4 (negative) and R5 (unknown category) both fire; R2/R3 do not since amount is negative.
    assert "R4" in rules
    assert "R5" in rules


# ---------------------------------------------------------------------------
# Helper unit tests
# ---------------------------------------------------------------------------


def test_canonical_set_known_values():
    assert CANONICAL_CATEGORY_NAMES == frozenset(
        {"travel", "meals", "software", "equipment", "office supplies", "training"}
    )


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("", ""),
        ("Travel", "travel"),
        ("  T&E ", "t&e"),
        ("OFFICE  SUPPLIES", "office supplies"),
    ],
)
def test_normalize_category(raw, expected):
    assert _normalize_category(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        (None, None),
        ("", None),
        ("75", 75.0),
        ("$1,250.50", 1250.5),
        (42, 42.0),
        ("abc", None),
    ],
)
def test_parse_amount(raw, expected):
    assert _parse_amount(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        (True, True),
        (False, False),
        ("true", True),
        ("FALSE", False),
        ("yes", True),
        ("no", False),
        ("1", True),
        ("0", False),
        (None, False),
        ("garbage", False),
    ],
)
def test_parse_bool(raw, expected):
    assert _parse_bool(raw) is expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("2026-01-15", "2026-01-15"),
        ("01/15/2026", "2026-01-15"),
        ("2026-01-15T12:00:00", "2026-01-15"),
        ("", ""),
    ],
)
def test_normalize_date(raw, expected):
    assert _normalize_date(raw) == expected
