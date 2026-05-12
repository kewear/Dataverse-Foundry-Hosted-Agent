"""Smoke test for the Teams webhook.

Reads TEAMS_WEBHOOK_URL from the environment (or .env next to the agent)
and posts a minimal "hello world" card. Prints the HTTP status + first
500 chars of the response body so you can tell legacy-connector vs
Workflow behavior apart.

Usage (PowerShell, from repo root):
    # option 1: rely on process env
    $env:TEAMS_WEBHOOK_URL = "<your-url>"
    python scripts\teams_smoke.py

    # option 2: let the script load the agent's .env
    python scripts\teams_smoke.py

Exit codes:
    0  - webhook accepted the card (HTTP < 400)
    1  - webhook rejected the card (HTTP >= 400)
    2  - TEAMS_WEBHOOK_URL not set
    3  - network / request error
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
from datetime import datetime, timezone

import requests


AGENT_ENV_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / "agent"
    / "src"
    / "github-copilot-invocations"
    / ".env"
)


def _load_agent_env() -> None:
    """Best-effort .env loader — no external dependency."""
    if os.environ.get("TEAMS_WEBHOOK_URL"):
        return
    if not AGENT_ENV_PATH.exists():
        return
    for raw_line in AGENT_ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _build_card() -> dict:
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return {
        "@type": "MessageCard",
        "@context": "https://schema.org/extensions",
        "themeColor": "2f9e44",
        "summary": "Zava webhook smoke test",
        "title": "Zava webhook smoke test",
        "text": (
            f"**Hello world** from `scripts/teams_smoke.py`.\n\n"
            f"If you can see this card, the legacy MessageCard format "
            f"is being accepted by the webhook.\n\n"
            f"_Posted at {now_iso}_"
        ),
    }


def main() -> int:
    _load_agent_env()
    url = (os.environ.get("TEAMS_WEBHOOK_URL") or "").strip()
    if not url:
        print("ERROR: TEAMS_WEBHOOK_URL is not set.", file=sys.stderr)
        print(f"  Checked process env and {AGENT_ENV_PATH}", file=sys.stderr)
        return 2

    # Redact the URL for logging — only show host + last 6 chars of path.
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        safe = f"{parsed.scheme}://{parsed.netloc}/…{parsed.path[-6:]}"
    except Exception:
        safe = "<unparseable>"
    print(f"POST to webhook: {safe}")

    card = _build_card()
    try:
        response = requests.post(url, json=card, timeout=10)
    except requests.RequestException as exc:
        print(f"ERROR: request failed: {exc}", file=sys.stderr)
        return 3

    body_preview = (response.text or "").strip()[:500]
    print(f"HTTP {response.status_code}")
    if body_preview:
        print(f"Body (first 500 chars): {body_preview}")
    else:
        print("Body: <empty>")

    if response.status_code >= 400:
        print("FAIL: webhook rejected the card.", file=sys.stderr)
        return 1

    print("OK: webhook accepted the card. Check the Teams channel.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
