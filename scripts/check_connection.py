"""Quick Dataverse connectivity check.

Run:  .\.venv\Scripts\python -m scripts.check_connection
"""
from __future__ import annotations

import sys

from dotenv import load_dotenv

from src.dataverse_client import DataverseClient, DataverseError


def main() -> int:
    load_dotenv()
    try:
        client = DataverseClient.from_env()
    except RuntimeError as e:
        print(f"[x] {e}")
        return 1

    print(f"[.] Connecting to {client.url} ...")
    try:
        who = client.whoami()
    except DataverseError as e:
        print(f"[x] Auth/WhoAmI failed: {e}")
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"[x] Unexpected error: {e}")
        return 1

    print("[+] Connected. WhoAmI ->")
    for k, v in who.items():
        if not k.startswith("@"):
            print(f"    {k}: {v}")

    # Bonus: confirm our target tables are visible
    for table in ("zava_expenses", "zava_failedexpenses"):
        try:
            data = client.get(f"{table}?$select=createdon&$top=1")
            print(f"[+] {table}: reachable ({len(data.get('value', []))} sample row)")
        except DataverseError as e:
            print(f"[!] Could not read {table}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
