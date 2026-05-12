# Act 1 — Developer Narrative Demo Script

**Purpose:** Record a walkthrough of a developer (+ AI coding agent with Dataverse
MCP, PAC CLI, and project skills) standing up the Zava Expense Pipeline solution.

**Setup before recording:**
- Terminal at the repo root (e.g. `<repo-root>/DataverseMCPon`) with Copilot CLI open
- `pac` authed against the target env (`pac org who` should show the same URL you set in `DATAVERSE_URL`, e.g. `https://orgxxxxxxxx.crm.dynamics.com`)
- `.env` populated
- Folder contents visible (skills/, artifacts/, src/, .env)

Issue each prompt below one at a time. Pause between prompts to let the agent work
and so the audience can follow along. Expected behavior after each prompt is in
italics — that's what the agent should do.

---

## Scene 1 — Discovery

**Prompt 1.1**
> What Dataverse environment am I currently connected to, and who am I connected as?

*Runs `pac org who`. Names the env, org URL, and user. Grounds the audience.*

**Prompt 1.2**
> We have two tables we care about: `zava_expense` and `zava_failedexpense`. Describe their schemas and tell me what they look like they're for.

*Uses Dataverse MCP `describe_table` on both. Narrates: expense headers + failure-reason shape.*

**Prompt 1.3**
> Read the skill at `skills/ExpenseReportBusinessRule.MD` and summarize the rules we'll need to enforce.

*Reads the markdown. Lists the six rules + the $75 threshold + category map.*

---

## Scene 2 — Project Governance (the skill is the star)

**Prompt 2.1**
> Before we touch any schema, read `skills/ZavaPublisherConvention.MD` and tell me what rules apply to creating columns in this project.

*Reads the skill. Calls out: zava publisher, ZavaExpensePipeline solution, the
`MSCRM.SolutionUniqueName` header, and the DO-NOTs including "do not use MCP
update_table in this env."*

**Prompt 2.2**
> Good. Now list all publishers in this env and confirm which one owns the `zava_` prefix.

*Uses Dataverse MCP `read_query` against the `publisher` table. Confirms the
`zava` publisher exists; notes the env default is `new`. This is the
**moment** where the skill's "don't use update_table" warning is justified live.*

---

## Scene 3 — Solution scaffolding

**Prompt 3.1**
> Create a local Dataverse solution project named `ZavaExpensePipeline` owned by the `zava` publisher, under a `solution/` folder in the repo.

*Runs `pac solution init --publisher-name zava --publisher-prefix zava
--outputDirectory .` inside `solution/ZavaExpensePipeline/`. Shows the generated
`.cdsproj` + `src/Other/Solution.xml`. Explains this is LOCAL source only —
the solution doesn't exist in Dataverse yet.*

**Prompt 3.2**
> Now create the same solution in the Dataverse environment, owned by the `zava` publisher.

*Uses Dataverse MCP `create_record` against the `solution` table with a
publisher lookup. Shows the new solution record. This is the "live MCP
creating a solution" demo moment.*

**Prompt 3.3**
> Add both `zava_expense` and `zava_failedexpense` to the solution as existing components.

*Runs `pac solution add-solution-component --solutionUniqueName
ZavaExpensePipeline --component zava_expense --componentType Entity` twice.
Shows each added.*

**Prompt 3.4**
> List the components that are now in the solution.

*MCP `read_query` against `solutioncomponent` joined to `solution` by
ZavaExpensePipeline uniquename. Shows two Entity rows.*

---

## Scene 4 — The "add a column" moment (skill-enforced)

**Prompt 4.1**
> The skill calls for a `needsreview` boolean and a `reviewreason` string on `zava_expense` so we can mark valid-but-questionable rows (like non-USD expenses). Add those two columns now — and follow `skills/ZavaPublisherConvention.MD` exactly.

*The agent recognizes: MCP `update_table` would apply the env default `new_`
prefix → skill forbids. Uses `scripts/add_columns.py` (or inlines the equivalent
Web API calls) which POSTs to `EntityDefinitions/Attributes` with the
`MSCRM.SolutionUniqueName: ZavaExpensePipeline` header and explicit SchemaNames
`zava_NeedsReview` and `zava_ReviewReason`. Also calls `PublishAllXml`.*

**Prompt 4.2**
> Verify the columns exist on `zava_expense` and show me their schema names.

*Uses Dataverse MCP `describe_table`. Audience sees `zava_needsreview BIT` and
`zava_reviewreason NVARCHAR(500)` — correct prefix, proving the skill worked.*

**Prompt 4.3** *(optional — publish is already done by the add script, but this reinforces the ALM story)*
> Publish all customizations explicitly via PAC CLI.

*PAC CLI `pac solution publish`. Fast no-op if already published.*

---

## Scene 5 — Package for source control

**Prompt 5.1**
> Export the `ZavaExpensePipeline` solution as an unmanaged zip under `solution/exports/`.

*PAC CLI `pac solution export --name ZavaExpensePipeline --managed false
--path solution/exports/`.*

**Prompt 5.2**
> Unpack the exported zip into `solution/src/` so it's source-controllable.

*PAC CLI `pac solution unpack --zipfile solution/exports/... --folder solution/src --packagetype Unmanaged`.
Lists the XML structure — Entity, Attribute, Publisher, Solution.*

**Prompt 5.3**
> Run a quick sanity check: grep the unpacked solution for any non-`zava_` prefixes on components we own. There should be none on the new columns.

*Runs grep. Surfaces two **historical** hits — optionset names like
`new_zava_expense_zava_category` and `new_zava_expense_zava_receiptattached`.
These belong to PRE-EXISTING columns (category, receiptattached) created before
this project. Our NEW columns (`zava_NeedsReview`, `zava_ReviewReason`) are
clean. Demo narrative: "the skill catches historical tech debt while keeping
our new work pristine."*

---

## Scene 6 — Close of Act 1

**Prompt 6.1**
> Give me a 5-bullet summary of what we just built, which Dataverse tools we used, and why.

*Agent recaps: MCP for discovery/verification + record CRUD later, PAC CLI for
solution lifecycle, Web API + skill for the prefix-safe column creation, skills
as the governance layer that directs all of the above.*

**Prompt 6.2** *(optional teaser to Act 2)*
> Great. In Act 2 we'll build the hosted agent that consumes a CSV and writes to these tables. Sketch what that container will do in 7 steps.

*Agent outlines: receive CSV → codegen validator from skill → sandboxed exec →
bulk-write via Web API `$batch` → Responses chat for Q&A via MCP → report.*

---

## Recording tips

- Zoom the terminal to ~18pt.
- Have `skills/ExpenseReportBusinessRule.MD` and `skills/ZavaPublisherConvention.MD`
  open in a side VS Code tab so the audience sees what the agent is reading.
- When the agent mentions the "don't use update_table" rule in Scene 4.1,
  pause on screen so the audience sees the skill's DO-NOT section.
- After Scene 4.2 (verify), zoom the `describe_table` output — the
  `zava_needsreview` line is the money shot.

## Cleanup (after recording)

Run the unwind:

```powershell
# From the repo root:
cd <repo-root>
# Windows:
.\.venv\Scripts\python -m scripts.unwind   # deletes the two columns + the solution
# macOS / Linux:
# .venv/bin/python -m scripts.unwind
Remove-Item -Recurse -Force solution        # deletes the local solution folder
```

Dry-run verified: the existing `zava_expense` / `zava_failedexpense` tables are
untouched, only our two new columns and the `ZavaExpensePipeline` solution are
removed. Ready for a clean re-take.
