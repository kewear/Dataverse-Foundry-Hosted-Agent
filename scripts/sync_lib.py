"""Sync shared library files between the canonical ``src/`` location and the
hosted-agent build context.

Why this exists
---------------
The hosted Foundry agent ships as a self-contained Docker image whose build
context is ``agent/src/github-copilot-invocations/``. Docker cannot ``COPY``
from outside the build context, so files that need to live in both places
(today: ``dataverse_client.py``) are physically duplicated. This script
keeps the copies byte-identical and fails loudly if they have drifted.

Usage
-----
    python scripts/sync_lib.py          # copy src -> agent
    python scripts/sync_lib.py --check  # verify they match (exit 0/1)
"""
from __future__ import annotations

import argparse
import filecmp
import pathlib
import shutil
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent

PAIRS = [
    (
        REPO_ROOT / "src" / "dataverse_client.py",
        REPO_ROOT / "agent" / "src" / "github-copilot-invocations" / "lib" / "dataverse_client.py",
    ),
]


def cmd_sync() -> int:
    changed = 0
    for source, target in PAIRS:
        if not source.exists():
            print(f"[x] missing source: {source}", file=sys.stderr)
            return 2
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and filecmp.cmp(source, target, shallow=False):
            print(f"[=] up to date: {target.relative_to(REPO_ROOT)}")
            continue
        shutil.copyfile(source, target)
        print(f"[+] synced: {source.relative_to(REPO_ROOT)} -> {target.relative_to(REPO_ROOT)}")
        changed += 1
    print(f"\nDone. {changed} file(s) updated, {len(PAIRS) - changed} already in sync.")
    return 0


def cmd_check() -> int:
    drift = []
    for source, target in PAIRS:
        if not target.exists():
            drift.append((source, target, "missing"))
            continue
        if not filecmp.cmp(source, target, shallow=False):
            drift.append((source, target, "out of sync"))
    if not drift:
        print("[+] All shared lib copies are in sync.")
        return 0
    print("[x] Drift detected:", file=sys.stderr)
    for source, target, reason in drift:
        print(
            f"    {source.relative_to(REPO_ROOT)} <-> "
            f"{target.relative_to(REPO_ROOT)} ({reason})",
            file=sys.stderr,
        )
    print("\nRun: python scripts/sync_lib.py", file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync shared lib files into the agent build context.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit non-zero if any pair is out of sync (CI-friendly).",
    )
    args = parser.parse_args()
    return cmd_check() if args.check else cmd_sync()


if __name__ == "__main__":
    sys.exit(main())
