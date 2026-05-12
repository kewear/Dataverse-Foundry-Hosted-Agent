"""Unwind Act 1 dry-run.

Reverses:
  1. Removes zava_NeedsReview and zava_ReviewReason columns from zava_expense
  2. Deletes the ZavaExpensePipeline solution from Dataverse
Local file cleanup (solution/ folder) is done by the accompanying PowerShell
unwind, not this script.
"""
from __future__ import annotations

import sys

from dotenv import load_dotenv

from src.dataverse_client import DataverseClient, DataverseError

TABLE = "zava_expense"
SOLUTION = "ZavaExpensePipeline"
COLUMNS = ["zava_needsreview", "zava_reviewreason"]


def delete_attribute(client: DataverseClient, logical: str) -> None:
    try:
        client.request(
            "DELETE",
            f"EntityDefinitions(LogicalName='{TABLE}')/Attributes(LogicalName='{logical}')",
        )
        print(f"[+] Deleted attribute {logical} from {TABLE}")
    except DataverseError as e:
        if e.status == 404:
            print(f"[=] Attribute {logical} already absent.")
            return
        raise


def delete_solution(client: DataverseClient) -> None:
    res = client.get(f"solutions?$filter=uniquename eq '{SOLUTION}'&$select=solutionid")
    values = res.get("value", [])
    if not values:
        print(f"[=] Solution {SOLUTION} already absent.")
        return
    sid = values[0]["solutionid"]
    client.request("DELETE", f"solutions({sid})")
    print(f"[+] Deleted solution {SOLUTION} ({sid})")


def main() -> int:
    load_dotenv()
    client = DataverseClient.from_env()
    try:
        for col in COLUMNS:
            delete_attribute(client, col)
        delete_solution(client)
    except DataverseError as e:
        print(f"[x] {e}")
        return 1
    print("[+] Environment clean.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
