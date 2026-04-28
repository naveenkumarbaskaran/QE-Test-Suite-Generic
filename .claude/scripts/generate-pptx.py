#!/usr/bin/env python3
"""
generate-pptx.py — Convert a /generate-ppt markdown outline to a .pptx file.

Usage:
  python3 generate-pptx.py --input deck.md --output deck.pptx [--theme sap]

Slide format expected in the markdown:
  ## Slide N: <Title>
  **Layout:** <layout>
  ### Content
  <content lines>
  ### Speaker Notes
  <notes lines>

Requires: pip3 install python-pptx
"""
from __future__ import annotations
import argparse
import re
import sys
from pathlib import Path

try:
    from pptx import Presentation
    from pptx.util import Inches, Pt, Emu
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
except ImportError:
    print("python-pptx not installed. Run: pip3 install python-pptx")
    sys.exit(1)

# ── SAP theme colours ──────────────────────────────────────────────────────────
SAP_BLUE     = RGBColor(0x00, 0x76, 0xBE)
SAP_DARK     = RGBColor(0x35, 0x44, 0x5B)
SAP_LIGHT_BG = RGBColor(0xF5, 0xF6, 0xF7)
WHITE        = RGBColor(0xFF, 0xFF, 0xFF)
TEXT_DARK    = RGBColor(0x32, 0x36, 0x3A)

# ── Slide parser ───────────────────────────────────────────────────────────────
SLIDE_RE   = re.compile(r'^##\s+Slide\s+\d+:\s+(.+)$', re.MULTILINE)
LAYOUT_RE  = re.compile(r'^\*\*Layout:\*\*\s+(.+)$', re.MULTILINE)
SECTION_RE = re.compile(r'^###\s+(.+)$', re.MULTILINE)

def parse_slides(text: str) -> list[dict]:
    """Parse markdown into a list of slide dicts."""
    # Split on slide headers
    parts = re.split(r'^---\s*$', text, flags=re.MULTILINE)
    slides = []
    for part in parts:
        m = SLIDE_RE.search(part)
        if not m:
            continue
        title = m.group(1).strip()

        lm = LAYOUT_RE.search(part)
        layout = lm.group(1).strip().lower() if lm else "bullet"

        # Extract content and speaker notes sections
        sections = re.split(r'^###\s+', part, flags=re.MULTILINE)
        content_text = ""
        notes_text   = ""
        for sec in sections:
            if sec.lower().startswith("content"):
                content_text = sec.split('\n', 1)[1].strip() if '\n' in sec else ""
            elif sec.lower().startswith("speaker notes"):
                notes_text = sec.split('\n', 1)[1].strip() if '\n' in sec else ""

        slides.append({
            "title":   title,
            "layout":  layout,
            "content": content_text,
            "notes":   notes_text,
        })
    return slides


# ── PPTX builder ──────────────────────────────────────────────────────────────
def set_bg(slide, color: RGBColor):
    from pptx.oxml.ns import qn
    from lxml import etree
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_title_slide(prs: Presentation, title: str, subtitle: str = ""):
    layout = prs.slide_layouts[0]  # title slide
    slide  = prs.slides.add_slide(layout)
    set_bg(slide, SAP_BLUE)

    tf = slide.shapes.title.text_frame
    tf.text = title
    tf.paragraphs[0].font.color.rgb = WHITE
    tf.paragraphs[0].font.size = Pt(36)
    tf.paragraphs[0].font.bold = True

    if subtitle and slide.placeholders[1]:
        sf = slide.placeholders[1].text_frame
        sf.text = subtitle
        sf.paragraphs[0].font.color.rgb = RGBColor(0xCC, 0xE5, 0xF5)
        sf.paragraphs[0].font.size = Pt(18)

    return slide


def add_content_slide(prs: Presentation, slide_data: dict):
    layout = prs.slide_layouts[1]  # title + content
    slide  = prs.slides.add_slide(layout)
    set_bg(slide, SAP_LIGHT_BG)

    # Title
    title_tf = slide.shapes.title.text_frame
    title_tf.text = slide_data["title"]
    p = title_tf.paragraphs[0]
    p.font.color.rgb = SAP_DARK
    p.font.size      = Pt(24)
    p.font.bold      = True

    # Content
    content = slide_data["content"]
    if slide.placeholders[1]:
        tf = slide.placeholders[1].text_frame
        tf.word_wrap = True
        first = True
        for line in content.splitlines():
            line = line.strip()
            if not line:
                continue
            # Strip markdown bullet chars
            line = re.sub(r'^[-*•]\s+', '', line)
            # Strip bold/italic markers
            line = re.sub(r'\*\*(.+?)\*\*', r'\1', line)
            line = re.sub(r'\*(.+?)\*', r'\1', line)
            if first:
                p = tf.paragraphs[0]
                first = False
            else:
                p = tf.add_paragraph()
            p.text       = line
            p.font.size  = Pt(14)
            p.font.color.rgb = TEXT_DARK
            p.level      = 1 if line.startswith('  ') else 0

    # Speaker notes
    if slide_data["notes"]:
        slide.notes_slide.notes_text_frame.text = slide_data["notes"]

    return slide


def build_pptx(slides: list[dict], output: Path):
    prs = Presentation()
    prs.slide_width  = Inches(13.33)
    prs.slide_height = Inches(7.5)

    for i, sd in enumerate(slides):
        if i == 0 or sd["layout"] == "title":
            add_title_slide(prs, sd["title"], sd["content"].splitlines()[0] if sd["content"] else "")
        else:
            add_content_slide(prs, sd)

    output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output))
    print(f"✅ Saved → {output}")


# ── CLI ────────────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description="Convert /generate-ppt markdown to .pptx")
    ap.add_argument("--input",  required=True, help="Input .md file")
    ap.add_argument("--output", required=True, help="Output .pptx file")
    ap.add_argument("--theme",  default="sap", help="Colour theme (sap)")
    args = ap.parse_args()

    md_path   = Path(args.input)
    pptx_path = Path(args.output)

    if not md_path.exists():
        print(f"Input not found: {md_path}")
        sys.exit(1)

    text   = md_path.read_text(encoding="utf-8")
    slides = parse_slides(text)

    if not slides:
        print("No slides found in markdown. Check format.")
        sys.exit(1)

    print(f"Parsed {len(slides)} slides from {md_path.name}")
    build_pptx(slides, pptx_path)


if __name__ == "__main__":
    main()
