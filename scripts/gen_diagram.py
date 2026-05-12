"""Generate target-solution architecture diagram as .excalidraw JSON."""
import json
from pathlib import Path

elements = []
uid = [0]


def nid(prefix="e"):
    uid[0] += 1
    return f"{prefix}_{uid[0]}"


COLORS = {
    "blue":    ("#0078D4", "#CFE4FA"),   # Developer / Copilot
    "purple":  ("#5C2D91", "#E8DAEF"),   # Skills
    "orange":  ("#F7630C", "#FFF4CE"),   # Tools
    "teal":    ("#0c8599", "#99e9f2"),   # Dataverse
    "green":   ("#107C10", "#DFF6DD"),   # Hosted agent
    "gray":    ("#495057", "#dee2e6"),   # Producer / neutral
}


def text(x, y, w, h, s, size=16, bold=False, align="left"):
    t = {
        "type": "text", "id": nid("t"), "x": x, "y": y,
        "width": w, "height": h, "text": s, "fontSize": size,
        "fontFamily": 2, "strokeColor": "#000000",
        "textAlign": align, "verticalAlign": "top",
    }
    elements.append(t)
    return t


def box(x, y, w, h, color, label, fill="hachure", size=14, stroke=2):
    stroke_c, bg = COLORS[color]
    box_id = nid("b")
    text_id = nid("bt")
    elements.append({
        "type": "rectangle", "id": box_id, "x": x, "y": y,
        "width": w, "height": h, "strokeColor": stroke_c,
        "backgroundColor": bg, "fillStyle": fill, "strokeWidth": stroke,
        "roundness": {"type": 3},
        "boundElements": [{"type": "text", "id": text_id}],
    })
    elements.append({
        "type": "text", "id": text_id, "x": x, "y": y,
        "width": w, "height": h, "text": label, "fontSize": size,
        "fontFamily": 2, "strokeColor": "#000000",
        "textAlign": "center", "verticalAlign": "middle",
        "containerId": box_id,
    })
    return box_id


def container(x, y, w, h, color, label):
    stroke_c, _ = COLORS[color]
    box_id = nid("c")
    elements.append({
        "type": "rectangle", "id": box_id, "x": x, "y": y,
        "width": w, "height": h, "strokeColor": stroke_c,
        "backgroundColor": "transparent", "fillStyle": "solid",
        "strokeWidth": 2, "roundness": {"type": 3},
    })
    text(x + 14, y + 8, w - 28, 24, label, size=14, bold=True)
    return box_id


def arrow(x1, y1, x2, y2, src=None, dst=None, color="#495057", stroke=2, label=None):
    dx, dy = x2 - x1, y2 - y1
    a = {
        "type": "arrow", "id": nid("a"), "x": x1, "y": y1,
        "width": abs(dx) or 1, "height": abs(dy) or 1,
        "strokeColor": color, "strokeWidth": stroke,
        "points": [[0, 0], [dx, dy]],
        "endArrowhead": "arrow",
    }
    if src:
        a["startBinding"] = {"elementId": src, "focus": 0, "gap": 6}
    if dst:
        a["endBinding"] = {"elementId": dst, "focus": 0, "gap": 6}
    elements.append(a)
    if label:
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        text(mx - 60, my - 10, 120, 20, label, size=11, align="center")


# ============ TITLE ============
text(30, 18, 1440, 36, "Zava Expense Pipeline — Target Solution Architecture", size=26, align="center")
text(30, 60, 1440, 22,
     "Act 1 (Design-time) builds the Dataverse solution with MCP + PAC CLI + skills.  "
     "Act 2 (Runtime) validates CSVs via a Foundry hosted agent.",
     size=13, align="center")

# ============ ACT 1 ============
container(30, 100, 1440, 410, "gray", "ACT 1 — BUILD  (Developer + Copilot CLI  →  Dataverse solution)")

# Developer column (blue)
dev = box(60, 150, 200, 70, "blue", "Developer\n(human)", size=14)
cli = box(60, 240, 200, 80, "blue", "Copilot CLI\n+ Dataverse Skills plugin", size=13)

# Skills column (purple)
skills_c = container(295, 150, 240, 340, "purple", "Project Skills  (governance)")
sk1 = box(315, 200, 200, 70, "purple", "ExpenseReportBusinessRule.MD", size=12)
sk2 = box(315, 290, 200, 70, "purple", "ZavaPublisherConvention.MD", size=12)
sk3 = box(315, 380, 200, 80, "purple", "dv-* skills\n(metadata, solution, sdk)", size=12)

# Tools column (orange)
tools_c = container(560, 150, 260, 340, "gray", "Dataverse Tooling")
t1 = box(580, 200, 220, 70, "orange", "Dataverse MCP\ndescribe / list / create_record", size=12)
t2 = box(580, 290, 220, 70, "orange", "PAC CLI\ninit • add-component • export • unpack", size=11)
t3 = box(580, 380, 220, 80, "orange", "Web API (raw)\nPOST /Attributes\n+ MSCRM.SolutionUniqueName", size=11)

# Target Dataverse (teal)
dv_c = container(845, 150, 420, 340, "teal", "Dataverse Environment  (DevOps-Test)")
dv1 = box(865, 200, 380, 60, "teal", "ZavaExpensePipeline  (unmanaged solution)", size=13)
dv2 = box(865, 275, 380, 80, "teal",
         "zava_expense\n+ zava_NeedsReview, zava_ReviewReason (new)", size=12)
dv3 = box(865, 370, 380, 60, "teal", "zava_failedexpense", size=13)

# Source control (neutral)
src = box(1290, 150, 170, 340, "gray", "solution/ folder\n\n(source-\ncontrolled\nafter export\n+ unpack)", size=12)

# Arrows in Act 1
arrow(260, 185, 295, 185, src=dev, dst=cli, color="#0078D4")       # dev -> cli (down)
arrow(260, 280, 315, 225, src=cli, dst=sk1, color="#5C2D91")       # cli -> skills
arrow(260, 280, 580, 235, src=cli, dst=t1, color="#F7630C")        # cli -> MCP
arrow(260, 300, 580, 325, src=cli, dst=t2, color="#F7630C")        # cli -> PAC
arrow(260, 320, 580, 420, src=cli, dst=t3, color="#F7630C")        # cli -> WebAPI
arrow(800, 235, 865, 230, src=t1, dst=dv1, color="#0c8599", label="create_record(solution)")
arrow(800, 325, 865, 305, src=t2, dst=dv2, color="#0c8599", label="add-component / publish")
arrow(800, 420, 865, 305, src=t3, dst=dv2, color="#0c8599", label="create columns")
arrow(1245, 225, 1290, 225, src=dv1, dst=src, color="#495057", label="pac export")

# ============ ACT 2 ============
container(30, 540, 1440, 500, "gray", "ACT 2 — RUNTIME  (CSV arrives  →  Foundry hosted agent  →  Dataverse)")

# Producer (neutral)
p1 = box(60, 600, 200, 60, "gray", "3rd-party\nexpense app", size=13)
p2 = box(60, 680, 200, 50, "gray", "CSV (expenses)", size=13)
p3 = box(60, 750, 200, 80, "gray", "Logic App\nHTTP → /invocations", size=12)

# Hosted agent container (green)
agent_c = container(295, 590, 730, 420, "green",
                    "Microsoft Foundry — Agent Service  (Hosted Agent container)")
# Row 1: entry + codegen
ag1 = box(320, 650, 330, 80, "green",
          "Invocations protocol\nPOST /invocations, /files", size=12)
ag2 = box(670, 650, 330, 80, "green",
          "Foundry model (codegen)\n→ emits validator.py per CSV", size=12)
# Row 2: sandbox + batch write
ag3 = box(320, 750, 330, 80, "green",
          "Validator sandbox (subprocess)\npandas  •  rules → (valid, invalid)", size=12)
ag4 = box(670, 750, 330, 80, "green",
          "Web API $batch writer\nbulk upsert valid + invalid", size=12)
# Row 3: responses + MCP
ag5 = box(320, 850, 330, 80, "green",
          "Responses protocol\nTeams / chat Q&A", size=12)
ag6 = box(670, 850, 330, 80, "green",
          "Dataverse MCP tool binding\nread_query / update_record", size=11)

# Dataverse runtime (teal)
dvr_c = container(1050, 590, 420, 420, "teal", "Dataverse (runtime)")
dvr1 = box(1070, 650, 380, 80, "teal",
           "zava_expense\nvalid + review rows", size=13)
dvr2 = box(1070, 750, 380, 80, "teal",
           "zava_failedexpense\nrejected rows + reason", size=13)
dvr3 = box(1070, 850, 380, 80, "teal",
           "Reads for Q&A\n(via MCP read_query)", size=13)

# Arrows in Act 2
arrow(260, 625, 60, 700, src=p1, dst=p2, color="#495057")
arrow(160, 730, 160, 750, src=p2, dst=p3, color="#495057")
arrow(260, 790, 320, 690, src=p3, dst=ag1, color="#107C10", label="HTTP POST")
arrow(650, 690, 670, 690, src=ag1, dst=ag2, color="#107C10", label="generate")
arrow(500, 730, 500, 750, src=ag2, dst=ag3, color="#107C10", label="exec")
arrow(650, 790, 670, 790, src=ag3, dst=ag4, color="#107C10", label="valid / invalid")
arrow(1000, 790, 1070, 690, src=ag4, dst=dvr1, color="#0c8599", label="$batch")
arrow(1000, 790, 1070, 790, src=ag4, dst=dvr2, color="#0c8599")
arrow(650, 890, 670, 890, src=ag5, dst=ag6, color="#107C10")
arrow(1000, 890, 1070, 890, src=ag6, dst=dvr3, color="#0c8599", label="MCP")

# ============ LEGEND / KEY INSIGHT ============
text(30, 1050, 1440, 20,
     "Design-time artifacts (solution, columns, skills) are committed to source control. "
     "Runtime is stateless — each CSV yields a freshly generated, deterministic validator.",
     size=12, align="center")

doc = {
    "type": "excalidraw",
    "version": 2,
    "source": "claude",
    "elements": elements,
    "appState": {"viewBackgroundColor": "#ffffff"},
}

out = Path(__file__).resolve().parent.parent / "docs" / "target-architecture.excalidraw"
out.write_text(json.dumps(doc, indent=2), encoding="utf-8")
print(f"Wrote {out} with {len(elements)} elements")
