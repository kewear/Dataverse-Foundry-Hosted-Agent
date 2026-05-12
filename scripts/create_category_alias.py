"""Create the zava_categoryalias table and seed alias rows.

The hosted expense pipeline hardcodes a six-row category map inside a skill
prompt. This script moves that reference data into Dataverse so the agent can
look it up at runtime via MCP (read_query) instead of from a frozen prompt.

Table design
------------
zava_categoryalias
  zava_aliastext           string (primary name) — the inbound alias, e.g. "T&E"
  zava_canonicalcategory   picklist — the canonical category, mirrors the
                           option values on zava_expense.zava_category

The picklist on the alias table is a *local* option set that duplicates the
values/ints of zava_expense.zava_category. They are not auto-synced; if the
expense option set changes, update this column too.

Usage
-----
    python scripts/create_category_alias.py

The script is idempotent: it checks for the entity and attribute before
creating, and upserts seed rows by alias text.
"""
from __future__ import annotations

import sys
from urllib.parse import quote

from dotenv import load_dotenv

from src.dataverse_client import DataverseClient, DataverseError

SOLUTION = "ZavaExpensePipeline"
ENTITY_SCHEMA = "zava_CategoryAlias"
ENTITY_LOGICAL = ENTITY_SCHEMA.lower()
ENTITY_SET = "zava_categoryaliases"

CANONICAL_OPTIONS = [
    (100000000, "TRAVEL"),
    (100000001, "MEALS"),
    (100000002, "SOFTWARE"),
    (100000003, "EQUIPMENT"),
    (100000004, "OFFICE_SUPPLIES"),
    (100000005, "TRAINING"),
]

SEED_ALIASES = [
    ("T&E", 100000000),
    ("Travel & Entertainment", 100000000),
    ("Travel and Entertainment", 100000000),
    ("Food", 100000001),
    ("Dining", 100000001),
    ("Meal", 100000001),
    ("SW", 100000002),
    ("Software License", 100000002),
    ("HW", 100000003),
    ("Hardware", 100000003),
    ("Office", 100000004),
    ("OS", 100000004),
    ("L&D", 100000005),
    ("Training & Development", 100000005),
]


def _label(text: str) -> dict:
    return {"LocalizedLabels": [{"Label": text, "LanguageCode": 1033}]}


def entity_body() -> dict:
    return {
        "@odata.type": "Microsoft.Dynamics.CRM.EntityMetadata",
        "SchemaName": ENTITY_SCHEMA,
        "DisplayName": _label("zava_CategoryAlias"),
        "DisplayCollectionName": _label("zava_CategoryAliases"),
        "Description": _label(
            "Maps inbound category text (aliases, acronyms) to a canonical "
            "expense category. Consumed by the hosted expense pipeline at "
            "runtime via MCP lookups."
        ),
        "HasActivities": False,
        "HasNotes": False,
        "OwnershipType": "UserOwned",
        "IsActivity": False,
        "Attributes": [
            {
                "@odata.type": "Microsoft.Dynamics.CRM.StringAttributeMetadata",
                "SchemaName": "zava_AliasText",
                "IsPrimaryName": True,
                "RequiredLevel": {"Value": "ApplicationRequired"},
                "MaxLength": 200,
                "FormatName": {"Value": "Text"},
                "DisplayName": _label("Alias Text"),
                "Description": _label(
                    "The inbound category text to map from (e.g. 'T&E', 'SW')."
                ),
            }
        ],
    }


def canonical_picklist_body() -> dict:
    return {
        "@odata.type": "Microsoft.Dynamics.CRM.PicklistAttributeMetadata",
        "SchemaName": "zava_CanonicalCategory",
        "RequiredLevel": {"Value": "ApplicationRequired"},
        "DisplayName": _label("Canonical Category"),
        "Description": _label(
            "The canonical expense category this alias maps to. Values "
            "mirror zava_expense.zava_category."
        ),
        "OptionSet": {
            "@odata.type": "Microsoft.Dynamics.CRM.OptionSetMetadata",
            "OptionSetType": "Picklist",
            "IsGlobal": False,
            "Options": [
                {
                    "Value": value,
                    "Label": _label(label),
                }
                for value, label in CANONICAL_OPTIONS
            ],
        },
    }


def ensure_entity(client: DataverseClient) -> None:
    try:
        existing = client.get(
            f"EntityDefinitions(LogicalName='{ENTITY_LOGICAL}')?$select=LogicalName"
        )
        if existing.get("LogicalName") == ENTITY_LOGICAL:
            print(f"[=] Entity {ENTITY_LOGICAL} already exists.")
            return
    except DataverseError as e:
        if e.status != 404:
            raise

    resp = client.request(
        "POST",
        "EntityDefinitions",
        json=entity_body(),
        headers={"MSCRM.SolutionUniqueName": SOLUTION},
    )
    print(f"[+] Created entity {ENTITY_LOGICAL} (status {resp.status_code})")


def ensure_canonical_column(client: DataverseClient) -> None:
    logical = "zava_canonicalcategory"
    try:
        existing = client.get(
            f"EntityDefinitions(LogicalName='{ENTITY_LOGICAL}')/Attributes(LogicalName='{logical}')?$select=LogicalName"
        )
        if existing.get("LogicalName") == logical:
            print(f"[=] Column {logical} already exists.")
            return
    except DataverseError as e:
        if e.status != 404:
            raise

    resp = client.request(
        "POST",
        f"EntityDefinitions(LogicalName='{ENTITY_LOGICAL}')/Attributes",
        json=canonical_picklist_body(),
        headers={"MSCRM.SolutionUniqueName": SOLUTION},
    )
    print(f"[+] Created column {logical} on {ENTITY_LOGICAL} (status {resp.status_code})")


def publish_all(client: DataverseClient) -> None:
    client.post("PublishAllXml", json=None)
    print("[+] Published all customizations.")


def _escape_odata(value: str) -> str:
    return value.replace("'", "''")


def seed_aliases(client: DataverseClient) -> None:
    print(f"[.] Seeding {len(SEED_ALIASES)} alias rows...")
    created = 0
    skipped = 0
    for alias, choice in SEED_ALIASES:
        filter_ = quote(f"zava_aliastext eq '{_escape_odata(alias)}'", safe="")
        existing = client.get(
            f"{ENTITY_SET}?$select=zava_categoryaliasid&$filter={filter_}"
        )
        if existing.get("value"):
            skipped += 1
            continue
        client.post(
            ENTITY_SET,
            json={
                "zava_aliastext": alias,
                "zava_canonicalcategory": choice,
            },
        )
        created += 1
    print(f"[+] Seed complete: {created} created, {skipped} already present.")


def main() -> int:
    load_dotenv()
    client = DataverseClient.from_env()
    try:
        ensure_entity(client)
        ensure_canonical_column(client)
        publish_all(client)
        seed_aliases(client)
    except DataverseError as e:
        print(f"[x] {e}")
        return 1
    print("[+] Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
