# Zava Expense Pipeline — Target Solution Architecture

> Design-time builds the Dataverse solution with **MCP + PAC CLI + skills**.
> Runtime validates CSVs via a **Foundry hosted agent** that generates a
> deterministic validator per file.

## Act 1 — Build (design time)

```mermaid
flowchart LR
    Dev([Developer]) --> CLI[Copilot CLI<br/>+ Dataverse Skills plugin]

    subgraph Skills [Project Skills]
        S1[ExpenseReportBusinessRule.MD]
        S2[ZavaPublisherConvention.MD]
        S3[dv-* skills]
    end

    subgraph Tools [Dataverse Tooling]
        T1[Dataverse MCP<br/>describe / create_record]
        T2[PAC CLI<br/>init • add-component • export]
        T3[Web API<br/>+ MSCRM.SolutionUniqueName]
    end

    subgraph DV [Dataverse env — DevOps-Test]
        D1[(ZavaExpensePipeline<br/>unmanaged solution)]
        D2[(zava_expense<br/>+ NeedsReview, ReviewReason)]
        D3[(zava_failedexpense)]
    end

    SRC[[solution/ folder<br/>source-controlled]]

    CLI --> Skills
    CLI --> T1
    CLI --> T2
    CLI --> T3
    T1 -->|create_record| D1
    T2 -->|add-component / publish| D2
    T3 -->|create zava_ columns| D2
    T2 -.->|export + unpack| SRC
    D1 --- D2
    D1 --- D3

    classDef blue fill:#CFE4FA,stroke:#0078D4
    classDef purple fill:#E8DAEF,stroke:#5C2D91
    classDef orange fill:#FFF4CE,stroke:#F7630C
    classDef teal fill:#99e9f2,stroke:#0c8599
    class Dev,CLI blue
    class S1,S2,S3 purple
    class T1,T2,T3 orange
    class D1,D2,D3 teal
```

## Act 2 — Runtime (hosted agent)

```mermaid
flowchart LR
    App([3rd-party expense app]) --> CSV[/CSV/]
    CSV --> LA[Logic App<br/>HTTP → /invocations]

    subgraph Agent [Microsoft Foundry — Hosted Agent container]
        direction TB
        A1[Invocations endpoint<br/>POST /invocations, /files]
        A2[Foundry model codegen<br/>→ validator.py per CSV]
        A3[Validator sandbox<br/>pandas • rules]
        A4[Web API $batch writer<br/>bulk valid + invalid]
        A5[Responses endpoint<br/>Teams / chat Q&A]
        A6[Dataverse MCP tool<br/>read_query / update]
        A1 --> A2 --> A3 --> A4
        A5 --> A6
    end

    LA --> A1

    subgraph DV2 [Dataverse — runtime]
        V1[(zava_expense<br/>valid + review rows)]
        V2[(zava_failedexpense<br/>rejected + reason)]
        V3[(Q&A reads)]
    end

    A4 -->|$batch upsert| V1
    A4 -->|$batch upsert| V2
    A6 -->|MCP read_query| V3

    classDef green fill:#DFF6DD,stroke:#107C10
    classDef teal fill:#99e9f2,stroke:#0c8599
    classDef gray fill:#F3F2F1,stroke:#495057
    class A1,A2,A3,A4,A5,A6 green
    class V1,V2,V3 teal
    class App,CSV,LA gray
```

## Legend

| Color  | Meaning                              |
| ------ | ------------------------------------ |
| Blue   | Developer / Copilot CLI              |
| Purple | Skills (governance / rules)          |
| Orange | Dataverse tooling (MCP, PAC, WebAPI) |
| Green  | Hosted-agent runtime components      |
| Teal   | Dataverse tables / solutions         |
| Gray   | External producer / source control   |

**Key insight:** Design-time artifacts (solution, columns, skills) are committed
to source control. Runtime is stateless — each CSV yields a freshly generated,
deterministic validator, audit-logged by hash.
