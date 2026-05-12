"""Make sibling packages importable from the repo root.

The hosted agent's library lives under
``agent/src/github-copilot-invocations/`` so its imports look like
``from lib.rules import ...`` when the agent is the working directory.
Tests run from the repo root, so we prepend that directory to
``sys.path`` here.
"""
from __future__ import annotations

import pathlib
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
AGENT_PACKAGE_ROOT = REPO_ROOT / "agent" / "src" / "github-copilot-invocations"

for path in (REPO_ROOT, AGENT_PACKAGE_ROOT):
    str_path = str(path)
    if str_path not in sys.path:
        sys.path.insert(0, str_path)
