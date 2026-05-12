"""Add zava_needsreview (bool) and zava_reviewreason (string) to zava_expense.

Uses Web API with MSCRM.SolutionUniqueName header so columns are created in
the ZavaExpensePipeline solution with the `zava_` prefix, regardless of the
environment's default publisher (which is `new`).
"""
from __future__ import annotations

import sys

from dotenv import load_dotenv

from src.dataverse_client import DataverseClient, DataverseError

SOLUTION = "ZavaExpensePipeline"
TABLE = "zava_expense"

needs_review_attr = {
    "@odata.type": "Microsoft.Dynamics.CRM.BooleanAttributeMetadata",
    "SchemaName": "zava_NeedsReview",
    "RequiredLevel": {"Value": "None"},
    "DisplayName": {"LocalizedLabels": [{"Label": "Needs Review", "LanguageCode": 1033}]},
    "Description": {"LocalizedLabels": [{"Label": "Set when a valid expense requires human review (e.g. non-USD).", "LanguageCode": 1033}]},
    "DefaultValue": False,
    "OptionSet": {
        "TrueOption": {"Value": 1, "Label": {"LocalizedLabels": [{"Label": "Yes", "LanguageCode": 1033}]}},
        "FalseOption": {"Value": 0, "Label": {"LocalizedLabels": [{"Label": "No", "LanguageCode": 1033}]}},
    },
}

review_reason_attr = {
    "@odata.type": "Microsoft.Dynamics.CRM.StringAttributeMetadata",
    "SchemaName": "zava_ReviewReason",
    "RequiredLevel": {"Value": "None"},
    "MaxLength": 500,
    "FormatName": {"Value": "Text"},
    "DisplayName": {"LocalizedLabels": [{"Label": "Review Reason", "LanguageCode": 1033}]},
    "Description": {"LocalizedLabels": [{"Label": "Human-readable reason for why this valid expense needs review.", "LanguageCode": 1033}]},
}


def add_attribute(client: DataverseClient, attr: dict) -> None:
    schema = attr["SchemaName"]
    logical = schema.lower()
    # Idempotent check: does it already exist?
    try:
        existing = client.get(
            f"EntityDefinitions(LogicalName='{TABLE}')/Attributes(LogicalName='{logical}')?$select=LogicalName"
        )
        if existing.get("LogicalName") == logical:
            print(f"[=] {schema} already exists on {TABLE}, skipping.")
            return
    except DataverseError as e:
        if e.status != 404:
            raise
    # Create it, solution-scoped
    resp = client.request(
        "POST",
        f"EntityDefinitions(LogicalName='{TABLE}')/Attributes",
        json=attr,
        headers={"MSCRM.SolutionUniqueName": SOLUTION},
    )
    print(f"[+] Created {schema} on {TABLE} (status {resp.status_code})")


def publish_all(client: DataverseClient) -> None:
    client.post(
        "PublishAllXml",
        json=None,
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    print("[+] Published all customizations.")


def main() -> int:
    load_dotenv()
    client = DataverseClient.from_env()
    print(f"[.] Adding columns to {TABLE} via solution {SOLUTION}...")
    try:
        add_attribute(client, needs_review_attr)
        add_attribute(client, review_reason_attr)
        publish_all(client)
    except DataverseError as e:
        print(f"[x] {e}")
        return 1
    print("[+] Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
