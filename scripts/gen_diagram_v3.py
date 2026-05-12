"""v3: smaller arrows, uniform text formatting (TITLE / subtitle pattern)."""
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

# Uniform font sizes
FS_TITLE = 24        # diagram title
FS_SUBTITLE = 13     # diagram subtitle / footer
FS_SECTION = 13      # container label
FS_BOX = 13          # ALL box text
FS_ARROW = 10        # arrow labels


def text(x, y, w, h, s, size=FS_BOX, align="center", color="#000000"):
    elements.append({
        "type": "text", "id": nid("t"), "x": x, "y": y,
        "width": w, "height": h, "text": s, "fontSize": size,
        "fontFamily": 2, "strokeColor": color,
        "textAlign": align, "verticalAlign": "top",
    })


def box(x, y, w, h, color, title, body="", fill="hachure"):
    """Uniform box: TITLE on line 1, blank line, body lines below.
    All at the same font size for visual consistency."""
    stroke_c, bg = COLORS[color]
    b = nid("b"); t = nid("bt")
    label = title if not body else f"{title}\n\n{body}"
    elements.append({
        "type": "rectangle", "id": b, "x": x, "y": y,
        "width": w, "height": h, "strokeColor": stroke_c,
        "backgroundColor": bg, "fillStyle": fill, "strokeWidth": 1.5,
        "roundness": {"type": 3},
        "boundElements": [{"type": "text", "id": t}],
    })
    elements.append({
        "type": "text", "id": t, "x": x, "y": y,
        "width": w, "height": h, "text": label, "fontSize": FS_BOX,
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
        "strokeWidth": 1.5, "roundness": {"type": 3},
    })
    text(x + 14, y + 10, w - 28, 20, label, size=FS_SECTION, align="left",
         color="#495057")
    return b


def arrow(x1, y1, x2, y2, src=None, dst=None, color="#495057",
          dashed=False, label=None):
    a = {
        "type": "arrow", "id": nid("a"), "x": x1, "y": y1,
        "width": max(abs(x2 - x1), 1), "height": max(abs(y2 - y1), 1),
        "strokeColor": color, "strokeWidth": 1,
        "points": [[0, 0], [x2 - x1, y2 - y1]],
        "endArrowhead": "triangle_outline",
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
        text(mx - 70, my - 20, 140, 16, label, size=FS_ARROW, color="#495057")


# =========== TITLE ===========
text(30, 20, 1440, 34,
     "Zava Expense Pipeline — Target Solution Architecture", size=FS_TITLE)
text(30, 60, 1440, 20,
     "Act 1 builds the Dataverse solution.   Act 2 validates CSVs via a Foundry hosted agent.",
     size=FS_SUBTITLE, color="#495057")

# =========== ACT 1 ===========
container(30, 100, 1440, 430, "gray",
          "ACT 1 — BUILD  (design time)")

s1 = box(70, 190, 230, 140, "blue",
         "DEVELOPER + CLI",
         "Copilot CLI\nwith Dataverse\nSkills plugin")

s2 = box(370, 190, 280, 140, "orange",
         "DATAVERSE TOOLING",
         "Dataverse MCP\nPAC CLI\nWeb API  (MSCRM header)")

s3 = box(720, 190, 360, 140, "teal",
         "DATAVERSE ENVIRONMENT",
         "ZavaExpensePipeline  (solution)\nzava_expense  +  new columns\nzava_failedexpense")

s4 = box(1150, 190, 260, 140, "gray",
         "SOURCE CONTROL",
         "solution/ folder\npac export + unpack")

arrow(300, 260, 370, 260, src=s1, dst=s2, label="invokes")
arrow(650, 260, 720, 260, src=s2, dst=s3, label="creates / publishes")
arrow(1080, 260, 1150, 260, src=s3, dst=s4, label="export")

sk = box(370, 380, 710, 110, "purple",
         "PROJECT SKILLS  (governance)",
         "ExpenseReportBusinessRule.MD     •     "
         "ZavaPublisherConvention.MD     •     dv-* plugin skills")
arrow(720, 380, 650, 330, src=sk, dst=s2, dashed=True, label="guides")

# =========== ACT 2 ===========
container(30, 560, 1440, 500, "gray",
          "ACT 2 — RUNTIME  (hosted agent processes each CSV)")

p = box(70, 650, 220, 360, "gray",
        "PRODUCER",
        "3rd-party\nexpense app\n\nCSV drop\n\nLogic App\n(HTTP trigger)")

agent_c = container(340, 650, 740, 360, "green",
                    "MICROSOFT FOUNDRY — HOSTED AGENT CONTAINER")

# Lane labels
text(360, 692, 700, 16, "Bulk CSV validation flow", size=11, color="#495057",
     align="left")
text(360, 852, 700, 16, "Conversational Q&A flow", size=11, color="#495057",
     align="left")

# Top row — 4 steps, uniform size
a1 = box(360, 715, 165, 85, "green", "INVOCATIONS", "POST /invocations")
a2 = box(545, 715, 165, 85, "green", "CODEGEN", "model emits\nvalidator.py")
a3 = box(730, 715, 165, 85, "green", "SANDBOX", "pandas\nvalidator")
a4 = box(915, 715, 165, 85, "green", "$BATCH WRITER", "bulk upsert")
arrow(525, 757, 545, 757, src=a1, dst=a2)
arrow(710, 757, 730, 757, src=a2, dst=a3)
arrow(895, 757, 915, 757, src=a3, dst=a4)

# Bottom row — 2 steps, uniform size
a5 = box(360, 875, 340, 90, "green", "RESPONSES", "Teams / chat Q&A")
a6 = box(720, 875, 340, 90, "green", "MCP TOOL",
         "read_query / update_record")
arrow(700, 920, 720, 920, src=a5, dst=a6)

# Runtime Dataverse
dvr = box(1130, 650, 300, 360, "teal",
          "DATAVERSE  (runtime)",
          "zava_expense\nvalid + review rows\n\n"
          "zava_failedexpense\nrejected + reason\n\n"
          "reads for Q&A")

arrow(290, 820, 360, 757, src=p, dst=a1, label="HTTP POST")
arrow(1080, 757, 1130, 757, src=a4, dst=dvr, label="$batch upsert")
arrow(1060, 920, 1130, 920, src=a6, dst=dvr, label="read_query")

text(30, 1075, 1440, 18,
     "Design-time artifacts are source-controlled.   "
     "Runtime is stateless — each CSV yields a freshly generated, deterministic validator.",
     size=FS_SUBTITLE, color="#495057")

doc = {
    "type": "excalidraw", "version": 2, "source": "claude",
    "elements": elements,
    "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None,
                 "zoom": {"value": 0.55}, "scrollX": 0, "scrollY": 0},
    "files": {},
}

out = Path(__file__).resolve().parent.parent / "docs" / "target-architecture.excalidraw"
out.write_text(json.dumps(doc, indent=2), encoding="utf-8")
print(f"Wrote {out} with {len(elements)} elements")
