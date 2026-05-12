"""Teams Incoming Webhook notifier for Zava expense run summaries.

Reads ``TEAMS_WEBHOOK_URL`` from the environment and posts a MessageCard
summarizing a run. This is a best-effort side-channel: if the webhook URL is
unset or the POST fails, we log a warning and return False so the agent's main
flow is never blocked by a notification failure.

Why this exists
---------------
The Foundry Responses protocol occasionally returns ``storage_error`` when
finalizing long-running background runs, which leaves the Logic App poller
with no final summary even though the Dataverse writes succeeded. Posting to
Teams at the end of the skill gives operators a reliable, visible signal.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

import requests


logger = logging.getLogger(__name__)


# Theme colors chosen for Teams MessageCard contrast.
_COLOR_SUCCESS = "2f9e44"  # green
_COLOR_WARNING = "e67700"  # amber
_COLOR_ERROR = "d13438"  # red


@dataclass
class TeamsNotifier:
    """Post MessageCard summaries to a Teams channel webhook."""

    webhook_url: str
    timeout_seconds: float = 10.0

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "TeamsNotifier | None":
        """Build a notifier from environment. Returns ``None`` when unset."""
        env = env if env is not None else os.environ
        url = (env.get("TEAMS_WEBHOOK_URL") or "").strip()
        if not url:
            logger.info("TEAMS_WEBHOOK_URL not set; Teams notifications disabled.")
            return None
        return cls(webhook_url=url)

    def notify_summary(
        self,
        *,
        total_rows: int,
        valid_count: int,
        rejected_rows: Sequence[Mapping[str, object]],
        flagged_rows: Sequence[Mapping[str, object]] = (),
        enriched_via_alias: int = 0,
        valid_written: int | None = None,
        rejected_written: int | None = None,
        validator_hash: str | None = None,
        run_label: str | None = None,
    ) -> bool:
        """Post a summary card. Returns True on success, False otherwise.

        ``rejected_rows`` entries should carry keys: ``id``, ``employee``,
        ``amount_fmt``, ``rule_id``, ``reason``.
        ``flagged_rows`` entries should carry: ``id``, ``currency``,
        ``amount_fmt``.
        """
        payload = self._build_payload(
            total_rows=total_rows,
            valid_count=valid_count,
            rejected_rows=rejected_rows,
            flagged_rows=flagged_rows,
            enriched_via_alias=enriched_via_alias,
            valid_written=valid_written,
            rejected_written=rejected_written,
            validator_hash=validator_hash,
            run_label=run_label,
        )
        try:
            response = requests.post(
                self.webhook_url,
                json=payload,
                timeout=self.timeout_seconds,
            )
        except requests.RequestException as exc:
            logger.warning("Teams webhook POST failed: %s", exc)
            return False
        if response.status_code >= 400:
            logger.warning(
                "Teams webhook returned %s: %s",
                response.status_code,
                response.text[:500],
            )
            return False
        logger.info("Teams summary posted (%s rejected, %s flagged).",
                    len(rejected_rows), len(flagged_rows))
        return True

    # ------------------------------------------------------------------
    # Payload construction
    # ------------------------------------------------------------------

    def _build_payload(
        self,
        *,
        total_rows: int,
        valid_count: int,
        rejected_rows: Sequence[Mapping[str, object]],
        flagged_rows: Sequence[Mapping[str, object]],
        enriched_via_alias: int = 0,
        valid_written: int | None = None,
        rejected_written: int | None = None,
        validator_hash: str | None,
        run_label: str | None,
    ) -> dict:
        rejected_count = len(rejected_rows)
        flagged_count = len(flagged_rows)

        if rejected_count == 0:
            color = _COLOR_SUCCESS
        elif rejected_count < max(1, total_rows // 10):
            color = _COLOR_WARNING
        else:
            color = _COLOR_ERROR

        title = "Zava Expense Run Complete"
        if run_label:
            title = f"{title} — {run_label}"

        summary_line = (
            f"**Processed {total_rows} rows** — "
            f"✅ {valid_count} valid"
        )
        if flagged_count:
            summary_line += f" ({flagged_count} flagged non-USD)"
        summary_line += f" &nbsp;•&nbsp; ❌ {rejected_count} rejected"

        body_sections: list[str] = [summary_line]

        # Dataverse write stats
        stats_parts: list[str] = []
        if valid_written is not None:
            stats_parts.append(f"📥 {valid_written} written to `zava_expense`")
        if rejected_written is not None:
            stats_parts.append(f"📥 {rejected_written} written to `zava_failedexpense`")
        if enriched_via_alias > 0:
            stats_parts.append(f"🔄 {enriched_via_alias} resolved via category alias")
        if stats_parts:
            body_sections.append("\n" + " &nbsp;•&nbsp; ".join(stats_parts))

        if rejected_count:
            body_sections.append("\n**Rejected rows**\n")
            body_sections.append(_rejected_table_markdown(rejected_rows))

        if flagged_count:
            body_sections.append("\n**Flagged (non-USD, accepted for review)**\n")
            body_sections.append(_flagged_list_markdown(flagged_rows))

        if validator_hash:
            short = validator_hash[:10]
            body_sections.append(f"\n_Validator sha256: `{short}…`_")

        text = "\n".join(body_sections)

        return {
            "@type": "MessageCard",
            "@context": "https://schema.org/extensions",
            "themeColor": color,
            "summary": title,
            "title": title,
            "text": text,
        }


# ----------------------------------------------------------------------
# Markdown helpers (module-level so they're easy to unit-test)
# ----------------------------------------------------------------------


_REJECT_HEADERS = ("ExpenseID", "Employee", "Amount", "Rule", "Reason")


def _rejected_table_markdown(rows: Iterable[Mapping[str, object]]) -> str:
    """Render a markdown table of rejected rows for Teams MessageCard.

    Teams renders standard pipe-table markdown. We keep the column set small
    so cards stay readable on narrow layouts.
    """
    lines = [
        "| " + " | ".join(_REJECT_HEADERS) + " |",
        "| " + " | ".join(["---"] * len(_REJECT_HEADERS)) + " |",
    ]
    for row in rows:
        cells = [
            _clean(row.get("id")),
            _clean(row.get("employee")),
            _clean(row.get("amount_fmt")),
            _clean(row.get("rule_id")),
            _clean(row.get("reason")),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _flagged_list_markdown(rows: Iterable[Mapping[str, object]]) -> str:
    parts = []
    for row in rows:
        expense_id = _clean(row.get("id"))
        currency = _clean(row.get("currency"))
        amount = _clean(row.get("amount_fmt"))
        parts.append(f"`{expense_id}` {currency} {amount}")
    return ", ".join(parts)


def _clean(value: object) -> str:
    if value is None:
        return ""
    text = str(value).replace("|", "\\|").replace("\n", " ").strip()
    return text
