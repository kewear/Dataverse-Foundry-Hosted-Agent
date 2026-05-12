"""Cleaner v2: linear pipeline, minimal arrows, skills as reference panel."""
import json
from pathlib import Path

elements = []
uid = [0]


def nid(p="e"):
    uid[0] += 1
    return f"{p}_{uid[0]}"


COLORS = {
    "blue":   ("#0078D4", "#CFE4FA"),
    "purple": ("#5C2D91", "#E8DAEF"),
    "orange": ("#F7630C", "#FFF4CE"),
    "teal":   ("#0c8599", "#99e9f2"),
    "green":  ("#107C10", "#DFF6DD"),
    "gray":   ("#495057", "#F3F2F1"),
}


def text(x, y, w, h, s, size=16, align="center", color="#000000"):
    elements.append({
        "type": "text", "id": nid("t"), "x": x, "y": y,
        "width": w, "height": h, "text": s, "fontSize": size,
        "fontFamily": 2, "strokeColor": color,
        "textAlign": align, "verticalAlign": "top",
    })


def box(x, y, w, h, color, label, size=14, stroke=2, fill="hachure"):
    stroke_c, bg = COLORS[color]
    b = nid("b"); t = nid("bt")
    elements.append({
        "type": "rectangle", "id": b, "x": x, "y": y,
        "width": w, "height": h, "strokeColor": stroke_c,
        "backgroundColor": bg, "fillStyle": fill, "strokeWidth": stroke,
        "roundness": {"type": 3},
        "boundElements": [{"type": "text", "id": t}],
    })
    elements.append({
        "type": "text", "id": t, "x": x, "y": y,
        "width": w, "height": h, "text": label, "fontSize": size,
        "fontFamily": 2, "strokeColor": "#000000",
        "textAlign": "center", "verticalAlign": "middle",
        "containerId": b,
    })
    return b


def container(x, y, w, h, color, label):
    stroke_c, _ = COLORS[color]
    b = nid("c")
    elements.append({
        "type": "rectangle", "id": b, "x": x, "y": y,
        "width": w, "height": h, "strokeColor": stroke_c,
        "backgroundColor": "transparent", "fillStyle": "solid",
        "strokeWidth": 2, "roundness": {"type": 3},
    })
    text(x + 14, y + 10, w - 28, 22, label, size=14, align="left")
    return b


def arrow(x1, y1, x2, y2, src=None, dst=None, color="#1e1e1e",
          stroke=2, dashed=False, label=None):
    a = {
        "type": "arrow", "id": nid("a"), "x": x1, "y": y1,
        "width": max(abs(x2 - x1), 1), "height": max(abs(y2 - y1), 1),
        "strokeColor": color, "strokeWidth": stroke,
        "points": [[0, 0], [x2 - x1, y2 - y1]],
        "endArrowhead": "arrow",
    }
    if dashed:
        a["strokeStyle"] = "dashed"
    if src:
        a["startBinding"] = {"elementId": src, "focus": 0, "gap": 6}
    if dst:
        a["endBinding"] = {"elementId": dst, "focus": 0, "gap": 6}
    elements.append(a)
    if label:
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        text(mx - 70, my - 22, 140, 20, label, size=11)


# =========== TITLE ===========
text(30, 20, 1440, 36,
     "Zava Expense Pipeline — Target Solution Architecture",
     size=26)
text(30, 62, 1440, 22,
     "Act 1 builds the Dataverse solution.   Act 2 validates CSVs via a Foundry hosted agent.",
     size=13, color="#495057")

# =========== ACT 1 ===========
container(30, 100, 1440, 420, "gray",
          "ACT 1 — BUILD  (design time, developer workstation)")

# Row of 4 pipeline stages, clean left-to-right
# Stage 1: Developer + CLI
s1 = box(70, 180, 230, 160, "blue",
         "Developer\n+\nCopilot CLI\n(Dataverse Skills)", size=15)

# Stage 2: Tooling (single box, items inside as plain text — no inner arrows)
s2 = box(370, 180, 280, 160, "orange",
         "Dataverse Tooling\n\n• Dataverse MCP\n• PAC CLI\n• Web API  (+ MSCRM header)",
         size=13)

# Stage 3: Dataverse env
s3 = box(720, 180, 360, 160, "teal",
         "Dataverse Environment\n\nZavaExpensePipeline (solution)\nzava_expense  +  new columns\nzava_failedexpense",
         size=13)

# Stage 4: Source control
s4 = box(1150, 180, 260, 160, "gray",
         "solution/ folder\n(source-controlled)\n\npac export + unpack",
         size=13)

# One clean arrow between each stage
arrow(300, 260, 370, 260, src=s1, dst=s2, label="invokes")
arrow(650, 260, 720, 260, src=s2, dst=s3, label="creates / publishes")
arrow(1080, 260, 1150, 260, src=s3, dst=s4, label="export")

# Skills panel below — reference only (dashed line up to tooling)
sk = box(370, 390, 710, 100, "purple",
         "Project Skills  (governance & business rules)\n\n"
         "ExpenseReportBusinessRule.MD      •      ZavaPublisherConvention.MD      •      dv-* plugin skills",
         size=12)
arrow(720, 390, 650, 340, src=sk, dst=s2, dashed=True, label="guides")

# =========== ACT 2 ===========
container(30, 550, 1440, 490, "gray",
          "ACT 2 — RUNTIME  (hosted agent processes each CSV)")

# Stage 1: Producer (stacked mini-flow, no arrows — implied top-to-bottom)
p = box(70, 620, 220, 380, "gray",
        "3rd-party\nexpense app\n\n↓\n\nCSV\n\n↓\n\nLogic App\n(HTTP trigger\n→ /invocations)",
        size=13)

# Stage 2: Hosted Agent container (one big box w/ horizontal pipeline inside)
agent_c = container(340, 620, 740, 380, "green",
                    "Microsoft Foundry — Hosted Agent container")

# Top row: Invocations pipeline (bulk CSV)
a1 = box(360, 680, 160, 90, "green", "Invocations\nPOST /invocations", size=12)
a2 = box(540, 680, 160, 90, "green", "Foundry model\ncodegen ⇒ validator.py", size=11)
a3 = box(720, 680, 160, 90, "green", "Validator\nsandbox (pandas)", size=12)
a4 = box(900, 680, 160, 90, "green", "Web API\n$batch writer", size=12)
arrow(520, 725, 540, 725, src=a1, dst=a2)
arrow(700, 725, 720, 725, src=a2, dst=a3)
arrow(880, 725, 900, 725, src=a3, dst=a4)

# Bottom row: Responses pipeline (chat Q&A)
a5 = box(360, 850, 330, 90, "green", "Responses endpoint\nTeams / chat Q&A", size=13)
a6 = box(720, 850, 340, 90, "green",
         "Dataverse MCP tool\nread_query / update_record", size=12)
arrow(690, 895, 720, 895, src=a5, dst=a6)

# Small label to separate the two flows
text(370, 790, 340, 20, "— Bulk CSV validation flow —", size=11, color="#495057")
text(370, 830, 340, 20, "— Conversational Q&A flow —", size=11, color="#495057")

# Stage 3: Dataverse runtime
dvr = box(1130, 620, 300, 380, "teal",
          "Dataverse (runtime)\n\nzava_expense\n(valid + review rows)\n\n"
          "zava_failedexpense\n(rejected + reason)\n\n"
          "reads for Q&A",
          size=12)

# Cross-container arrows (kept minimal, all flow rightward)
arrow(290, 810, 360, 725, src=p, dst=a1, label="HTTP POST")
arrow(1060, 725, 1130, 725, src=a4, dst=dvr, label="$batch upsert")
arrow(1060, 895, 1130, 895, src=a6, dst=dvr, label="read_query")

# Footer note
text(30, 1050, 1440, 20,
     "Design-time artifacts are source-controlled.  Runtime is stateless — each CSV yields a freshly generated, deterministic validator.",
     size=12, color="#495057")

doc = {
    "type": "excalidraw",
    "version": 2,
    "source": "claude",
    "elements": elements,
    "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None,
                 "zoom": {"value": 0.55}, "scrollX": 0, "scrollY": 0},
    "files": {},
}

out = Path(__file__).resolve().parent.parent / "docs" / "target-architecture.excalidraw"
out.write_text(json.dumps(doc, indent=2), encoding="utf-8")
print(f"Wrote {out} with {len(elements)} elements")
