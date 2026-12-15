"""Export the 830-point breadboard wiring guide to Word."""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


SOURCE = Path("docs/ASSEMBLY_WIRING_830.md")
OUTPUT_DIR = Path(r"A:\1.待办\26.10.30【个人】智能窗C99大创软件部分")
DOCX_PATH = OUTPUT_DIR / "智能环境自适应旋转窗-830孔面包板接线说明.docx"
PDF_PATH = OUTPUT_DIR / "智能环境自适应旋转窗-830孔面包板接线说明.pdf"
MD_PATH = OUTPUT_DIR / "智能环境自适应旋转窗-830孔面包板接线说明.md"

NAVY = "1D3B56"
BLUE = "1677FF"
INK = "1D2433"
MUTED = "667487"
RED = "C8242D"
ORANGE = "D96B00"
GREEN = "008F28"


def set_run(run, *, name: str = "Microsoft YaHei", size: float = 10,
            bold: bool = False, color: str = INK) -> None:
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    run.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)


def shade(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_margins(cell) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    margins = tc_pr.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        tc_pr.append(margins)
    for side in ("top", "start", "bottom", "end"):
        node = margins.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            margins.append(node)
        node.set(qn("w:w"), "90")
        node.set(qn("w:type"), "dxa")


def clean(text: str) -> str:
    return text.replace("**", "").replace("`", "").strip()


def add_table(doc: Document, lines: list[str]) -> None:
    rows = []
    for line in lines:
        cells = [clean(value) for value in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", value) for value in cells):
            continue
        rows.append(cells)
    if not rows:
        return
    columns = max(len(row) for row in rows)
    table = doc.add_table(rows=1, cols=columns)
    table.style = "Table Grid"
    table.autofit = True
    for index in range(columns):
        cell = table.rows[0].cells[index]
        cell.text = rows[0][index] if index < len(rows[0]) else ""
        shade(cell, NAVY)
        set_margins(cell)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        for paragraph in cell.paragraphs:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in paragraph.runs:
                set_run(run, name="Microsoft YaHei", size=8.5, bold=True, color="FFFFFF")
    for row_index, values in enumerate(rows[1:]):
        row = table.add_row()
        for index in range(columns):
            cell = row.cells[index]
            cell.text = values[index] if index < len(values) else ""
            set_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if row_index % 2:
                shade(cell, "F4F7FA")
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    set_run(run, size=8.5)
    doc.add_paragraph()


def add_callout(doc: Document, lines: list[str]) -> None:
    table = doc.add_table(rows=1, cols=1)
    cell = table.cell(0, 0)
    shade(cell, "FFF7E8")
    set_margins(cell)
    cell.paragraphs[0].text = ""
    for index, line in enumerate(lines):
        text = clean(line.lstrip(">").strip())
        if not text:
            continue
        paragraph = cell.paragraphs[0] if index == 0 else cell.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(3)
        run = paragraph.add_run(text)
        set_run(run, size=9.5, bold=text.startswith("安全边界"), color=ORANGE)
    doc.add_paragraph()


def build() -> None:
    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.7)
    section.bottom_margin = Cm(1.6)
    section.left_margin = Cm(1.8)
    section.right_margin = Cm(1.8)

    normal = doc.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10)
    normal.paragraph_format.line_spacing = 1.25
    normal.paragraph_format.space_after = Pt(5)

    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped:
            index += 1
            continue
        if stripped.startswith("```"):
            code_lines = []
            index += 1
            while index < len(lines) and not lines[index].strip().startswith("```"):
                code_lines.append(lines[index])
                index += 1
            paragraph = doc.add_paragraph()
            paragraph.paragraph_format.left_indent = Cm(0.5)
            run = paragraph.add_run("\n".join(code_lines))
            set_run(run, name="Consolas", size=9, color=NAVY)
            index += 1
            continue
        if stripped.startswith("|"):
            table_lines = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_lines.append(lines[index])
                index += 1
            add_table(doc, table_lines)
            continue
        if stripped.startswith(">"):
            callout = []
            while index < len(lines) and lines[index].strip().startswith(">"):
                callout.append(lines[index])
                index += 1
            add_callout(doc, callout)
            continue
        if stripped.startswith("# "):
            paragraph = doc.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = paragraph.add_run(clean(stripped[2:]))
            set_run(run, name="Microsoft YaHei", size=20, bold=True, color=NAVY)
        elif stripped.startswith("## "):
            paragraph = doc.add_heading(level=1)
            run = paragraph.add_run(clean(stripped[3:]))
            set_run(run, name="Microsoft YaHei", size=14, bold=True, color=NAVY)
        elif stripped.startswith("- [ ] "):
            paragraph = doc.add_paragraph(style="List Bullet")
            run = paragraph.add_run("□ " + clean(stripped[6:]))
            set_run(run, size=9.5)
        elif stripped.startswith("- "):
            paragraph = doc.add_paragraph(style="List Bullet")
            run = paragraph.add_run(clean(stripped[2:]))
            set_run(run)
        elif re.match(r"\d+\.\s", stripped):
            paragraph = doc.add_paragraph(style="List Number")
            run = paragraph.add_run(clean(re.sub(r"^\d+\.\s*", "", stripped)))
            set_run(run)
        else:
            paragraph = doc.add_paragraph()
            paragraph.paragraph_format.first_line_indent = Cm(0.7)
            run = paragraph.add_run(clean(stripped))
            set_run(run)
        index += 1

    doc.core_properties.title = "智能环境自适应旋转窗830孔面包板接线说明"
    doc.core_properties.author = "LJYI2120"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    doc.save(DOCX_PATH)
    MD_PATH.write_text(SOURCE.read_text(encoding="utf-8"), encoding="utf-8")


if __name__ == "__main__":
    build()
    print(DOCX_PATH)
    print(PDF_PATH)
    print(MD_PATH)
