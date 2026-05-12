"""Tests for Teams notifier markdown helpers."""
from __future__ import annotations

from lib.teams_notifier import (
    _clean,
    _flagged_list_markdown,
    _rejected_table_markdown,
)


def test_clean_escapes_pipes_and_strips_newlines():
    assert _clean("a|b\nc") == "a\\|b c"


def test_clean_handles_none_and_numbers():
    assert _clean(None) == ""
    assert _clean(42) == "42"


def test_rejected_table_has_header_and_row():
    rows = [
        {
            "id": "E1",
            "employee": "Alice",
            "amount_fmt": "$1,500.00",
            "rule_id": "R2,R3",
            "reason": "R2: missing receipt; R3: high amount no receipt",
        }
    ]
    out = _rejected_table_markdown(rows)
    lines = out.splitlines()
    assert lines[0].startswith("| ExpenseID |")
    assert "---" in lines[1]
    assert "Alice" in lines[2]
    assert "R2,R3" in lines[2]


def test_rejected_table_handles_missing_keys():
    rows = [{}]
    out = _rejected_table_markdown(rows)
    assert out.count("\n") == 2
    assert out.endswith("|  |  |  |  |  |")


def test_flagged_list_renders_currency_and_amount():
    rows = [
        {"id": "E1", "currency": "EUR", "amount_fmt": "EUR 100.00"},
        {"id": "E2", "currency": "CAD", "amount_fmt": "CAD 50.00"},
    ]
    out = _flagged_list_markdown(rows)
    assert "`E1` EUR EUR 100.00" in out
    assert "`E2` CAD CAD 50.00" in out
    assert out.count(",") == 1
