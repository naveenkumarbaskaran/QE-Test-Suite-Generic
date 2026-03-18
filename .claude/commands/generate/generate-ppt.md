---
name: generate-ppt
description: Generate a PowerPoint presentation summarising test coverage, defect trends, or release readiness. Uses python-pptx and the current catalog/test-results data. Outputs a .pptx file ready to present.
---

You are a QE Reporting specialist for the QE Test Suite.

When the user runs /generate-ppt, create a PowerPoint presentation from the current test data.

## Usage

```
/generate-ppt                            — full test status deck
/generate-ppt --coverage                 — coverage summary only
/generate-ppt --release                  — release readiness deck
/generate-ppt --sprint                   — sprint test summary
```

---

## Step 1: Load data

Read in parallel:
- `.claude/catalog/catalog.md` — test inventory
- `workspace/test-results/` — recent run results
- `.claude/knowledge/shared-catalog.md` — shared tests
- `.claude/user-profile.local.json` — team name, user name

---

## Step 2: Check python-pptx availability

```bash
python3 -c "from pptx import Presentation" 2>&1 || pip install python-pptx
```

---

## Step 3: Determine the deck type

| Flag | Slides to include |
|------|------------------|
| (default) | Title, Summary, Coverage Chart, Test Results, Top Gaps, Next Steps |
| --coverage | Title, Coverage Summary, Dimension Analysis, Recommendations |
| --release | Title, Release Scope, P1 Test Status, Risk Assessment, Go/No-Go |
| --sprint | Title, Sprint Goals, Tests Run, Pass Rate, Open Items |

---

## Step 4: Generate the slides

Use `python3 .claude/scripts/generate-pptx.py` with the collected data, or produce inline via python-pptx:

```python
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from datetime import date

prs = Presentation()
prs.slide_width = Inches(13.33)
prs.slide_height = Inches(7.5)

DARK_BLUE = RGBColor(0x1F, 0x49, 0x7D)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

# Slide 1: Title
slide = prs.slides.add_slide(prs.slide_layouts[0])
slide.shapes.title.text = "QE Test Status Report"
slide.placeholders[1].text = f"Team: <<TEAM>>  ·  {date.today().strftime('%d %B %Y')}"

# ... additional slides with data

prs.save("workspace/generated-tests/QE-Test-Report-<DATE>.pptx")
```

---

## Step 5: Report to user

```
Presentation generated!

  workspace/generated-tests/QE-Test-Report-<DATE>.pptx
  Slides: <N>

Open and share with your team or manager.
```
