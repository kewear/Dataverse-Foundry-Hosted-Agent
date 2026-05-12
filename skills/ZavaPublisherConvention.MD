---
name: ZavaPublisherConvention
applies_to: any schema or solution work in this repository
priority: must-follow
---

# Zava Publisher & Solution Convention

This project has a strict publisher and solution convention. Any agent
(Copilot CLI, Claude Code, the hosted agent, or a human developer) must
follow it before making schema changes or packaging artifacts.

## Canonical values

| Setting | Value |
| --- | --- |
| Publisher unique name | `zava` |
| Publisher display name | `Zava` |
| Publisher prefix | `zava` |
| Publisher id | `<your-publisher-guid>` (run `pac publisher list` after `pac solution init`) |
| Project solution unique name | `ZavaExpensePipeline` |
| Project solution display name | `Zava Expense Pipeline` |
| Target environment URL | `https://orgxxxxxxxx.crm.dynamics.com` (set per environment via `DATAVERSE_URL`) |

All **new** tables, columns, choices, relationships, or web resources
created by this project **must** use the `zava_` prefix and be owned by
the `zava` publisher. They must be added as components to the
`ZavaExpensePipeline` solution.

## Why this matters

The environment's default publisher is `new` (prefix `new_`). Tools that
rely on the environment default — including the **Dataverse MCP
`update_table`** tool and the Dataverse portal "quick create" — will
create customizations under `new_` unless explicitly directed otherwise.
That pollutes the solution, breaks downstream ALM, and is NOT acceptable
in this repository.

## Correct tool for each task

| Task | Correct tool | Why |
| --- | --- | --- |
| **Add a column to an existing table** | **Web API** `POST EntityDefinitions(LogicalName='<table>')/Attributes` with an explicit `SchemaName` starting `zava_`, executed in the context of the `ZavaExpensePipeline` solution via the `MSCRM.SolutionUniqueName` header | Only this path guarantees the `zava_` prefix regardless of env default |
| **Create a new table** | **PAC CLI** inside the solution folder, or Web API with the solution header | Both force the prefix via the solution's publisher |
| **Create the project solution** | **PAC CLI** `pac solution init --publisher-name zava --publisher-prefix zava` | Canonical ALM entry point |
| **Register an existing table into the solution** | **PAC CLI** `pac solution add-solution-component --solution-name ZavaExpensePipeline --component <guid-or-name> --component-type Entity` | Keeps the table governed |
| **Publish customizations** | **PAC CLI** `pac solution publish` or Web API `PublishXml` | Either is fine |
| **Export / unpack / pack solution** | **PAC CLI** `pac solution export/unpack/pack` | ALM standard |
| **Quick schema discovery** | **Dataverse MCP** `describe_table`, `list_tables` | Fine — read-only, no prefix risk |
| **Record CRUD at runtime** | Dataverse MCP (for agentic/small) or Web API `$batch` (for bulk) | Both honor existing schema names |

## DO NOT

- ❌ Call **Dataverse MCP `update_table` to create columns** on any
  `zava_*` table in this env — it will apply the `new_` prefix.
  Use the Web API route above instead.
- ❌ Call **Dataverse MCP `create_table`** without first switching the
  default publisher (risky, env-wide) or use it only with full awareness
  that it will use `new_`. Prefer PAC CLI with this solution.
- ❌ Modify the Default Solution. All changes must flow through
  `ZavaExpensePipeline`.
- ❌ Change the environment's default publisher. That affects other
  projects in this shared env.

## Adding a column — the canonical recipe

```http
POST {DATAVERSE_URL}/api/data/v9.2/EntityDefinitions(LogicalName='zava_expense')/Attributes
Content-Type: application/json
MSCRM.SolutionUniqueName: ZavaExpensePipeline

{
  "@odata.type": "Microsoft.Dynamics.CRM.BooleanAttributeMetadata",
  "SchemaName": "zava_NeedsReview",
  "DisplayName": { "LocalizedLabels": [ { "Label": "Needs Review", "LanguageCode": 1033 } ] },
  "Description":  { "LocalizedLabels": [ { "Label": "Set when a valid expense requires human review (e.g. non-USD).", "LanguageCode": 1033 } ] },
  "RequiredLevel": { "Value": "None" },
  "DefaultValue": false,
  "OptionSet": {
    "TrueOption":  { "Value": 1, "Label": { "LocalizedLabels": [ { "Label": "Yes", "LanguageCode": 1033 } ] } },
    "FalseOption": { "Value": 0, "Label": { "LocalizedLabels": [ { "Label": "No",  "LanguageCode": 1033 } ] } }
  }
}
```

Verify with `DataverseMcp...describe_table('zava_expense')` afterwards.

## Verification gate

Before committing any solution export or unpack, check that every
component's `SchemaName` begins with `zava_`. Any `new_`, `cr<NNN>_`, or
other prefix in the project artifacts indicates a convention violation
and must be remediated before merge.
