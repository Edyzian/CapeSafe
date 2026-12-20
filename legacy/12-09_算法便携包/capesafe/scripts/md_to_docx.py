# -*- coding: utf-8 -*-
"""把 Markdown 文档转换成 Word（.docx），方便队长直接粘进研究报告/软件说明书。

用法：
    python scripts/md_to_docx.py docs/B算法说明附录.md
    python scripts/md_to_docx.py docs/B算法说明附录.md docs/B算法说明附录.docx

支持：# 标题（1—4 级）、表格（| a | b |）、无序/有序列表、引用块（>）、
代码块（```）、**加粗**、`行内代码`、分隔线。中文字体设为宋体、英文 Times New Roman。
"""

from __future__ import annotations

import os
import re
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BODY_CN = "宋体"
BODY_EN = "Times New Roman"
CODE_FONT = "Consolas"
HEADING_CN = "黑体"

INLINE_BOLD = re.compile(r"\*\*(.+?)\*\*")
INLINE_CODE = re.compile(r"`([^`]+)`")


# ---------------------------------------------------------------------------
# 字体工具
# ---------------------------------------------------------------------------
def set_run_font(run, cn: str = BODY_CN, en: str = BODY_EN, size: float | None = None,
                 bold: bool | None = None, color: RGBColor | None = None) -> None:
    run.font.name = en
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(fonts)
    fonts.set(qn("w:ascii"), en)
    fonts.set(qn("w:hAnsi"), en)
    fonts.set(qn("w:eastAsia"), cn)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


def add_inline(paragraph, text: str, size: float = 10.5, base_bold: bool = False) -> None:
    """把一行文本按 **加粗** / `代码` 拆成 run 写进段落。"""
    # 先把加粗和行内代码切出来：用交替的正则拆分
    tokens: list[tuple[str, str]] = []  # (kind, text)
    position = 0
    pattern = re.compile(r"(\*\*.+?\*\*|`[^`]+`)")
    for match in pattern.finditer(text):
        if match.start() > position:
            tokens.append(("text", text[position:match.start()]))
        raw = match.group(0)
        if raw.startswith("**"):
            tokens.append(("bold", raw[2:-2]))
        else:
            tokens.append(("code", raw[1:-1]))
        position = match.end()
    if position < len(text):
        tokens.append(("text", text[position:]))
    if not tokens:
        tokens = [("text", text)]

    for kind, content in tokens:
        run = paragraph.add_run(content)
        if kind == "bold":
            set_run_font(run, size=size, bold=True)
        elif kind == "code":
            set_run_font(run, en=CODE_FONT, size=size - 0.5, color=RGBColor(0xB0, 0x30, 0x30))
        else:
            set_run_font(run, size=size, bold=base_bold)


# ---------------------------------------------------------------------------
# Markdown 解析
# ---------------------------------------------------------------------------
def parse_table_row(line: str) -> list[str]:
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    return cells


def is_separator_row(cells: list[str]) -> bool:
    return all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells if cell != "")


def clean_cell(text: str) -> str:
    """表格单元格里的行内标记去掉，保留纯文本+加粗信息（这里简化为纯文本）。"""
    text = text.replace("**", "")
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return text.strip()


def convert(markdown_text: str, doc: Document) -> None:
    lines = markdown_text.splitlines()
    index = 0
    n = len(lines)

    while index < n:
        line = lines[index]
        stripped = line.strip()

        # 代码块
        if stripped.startswith("```"):
            index += 1
            code_lines: list[str] = []
            while index < n and not lines[index].strip().startswith("```"):
                code_lines.append(lines[index])
                index += 1
            index += 1  # 跳过结束的 ```
            paragraph = doc.add_paragraph()
            paragraph.paragraph_format.left_indent = Cm(0.5)
            paragraph.paragraph_format.space_before = Pt(3)
            paragraph.paragraph_format.space_after = Pt(3)
            run = paragraph.add_run("\n".join(code_lines))
            set_run_font(run, en=CODE_FONT, size=9)
            continue

        # 空行
        if not stripped:
            index += 1
            continue

        # 分隔线
        if re.fullmatch(r"-{3,}|\*{3,}", stripped):
            index += 1
            continue

        # 标题
        heading = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if heading:
            level = len(heading.group(1))
            text = heading.group(2).strip()
            paragraph = doc.add_heading(level=min(level, 4))
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            add_inline(paragraph, text, size={1: 16, 2: 14, 3: 12, 4: 11}[min(level, 4)], base_bold=True)
            for run in paragraph.runs:
                set_run_font(run, cn=HEADING_CN, size={1: 16, 2: 14, 3: 12, 4: 11}[min(level, 4)],
                             bold=True, color=RGBColor(0x1F, 0x3A, 0x5F))
            index += 1
            continue

        # 表格
        if stripped.startswith("|") and stripped.endswith("|"):
            table_lines: list[str] = []
            while index < n and lines[index].strip().startswith("|"):
                table_lines.append(lines[index])
                index += 1
            rows = [parse_table_row(raw) for raw in table_lines]
            rows = [row for row in rows if not is_separator_row(row)]
            if not rows:
                continue
            n_cols = max(len(row) for row in rows)
            table = doc.add_table(rows=0, cols=n_cols)
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            for row_index, row in enumerate(rows):
                cells = table.add_row().cells
                for col_index in range(n_cols):
                    text = row[col_index] if col_index < len(row) else ""
                    paragraph = cells[col_index].paragraphs[0]
                    paragraph.paragraph_format.space_before = Pt(1)
                    paragraph.paragraph_format.space_after = Pt(1)
                    run = paragraph.add_run(clean_cell(text))
                    set_run_font(run, size=9, bold=(row_index == 0))
            paragraph = doc.add_paragraph()
            paragraph.paragraph_format.space_after = Pt(3)
            continue

        # 引用块
        if stripped.startswith(">"):
            text = stripped.lstrip(">").strip()
            paragraph = doc.add_paragraph()
            paragraph.paragraph_format.left_indent = Cm(0.6)
            paragraph.paragraph_format.space_before = Pt(2)
            paragraph.paragraph_format.space_after = Pt(2)
            add_inline(paragraph, text, size=10)
            for run in paragraph.runs:
                run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
            index += 1
            continue

        # 无序列表
        bullet = re.match(r"^[-*+]\s+(.*)$", stripped)
        if bullet:
            paragraph = doc.add_paragraph(style="List Bullet")
            add_inline(paragraph, bullet.group(1), size=10.5)
            index += 1
            continue

        # 有序列表
        numbered = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if numbered:
            paragraph = doc.add_paragraph(style="List Number")
            add_inline(paragraph, numbered.group(2), size=10.5)
            index += 1
            continue

        # 普通段落
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.first_line_indent = Cm(0.0)
        paragraph.paragraph_format.space_before = Pt(2)
        paragraph.paragraph_format.space_after = Pt(2)
        paragraph.paragraph_format.line_spacing = 1.3
        add_inline(paragraph, stripped, size=10.5)
        index += 1


def build_document(markdown_path: str, docx_path: str | None = None) -> str:
    with open(markdown_path, "r", encoding="utf-8") as handle:
        markdown_text = handle.read()

    doc = Document()
    # 页面设置：A4，2.5 cm 边距
    section = doc.sections[0]
    section.top_margin = section.bottom_margin = Cm(2.5)
    section.left_margin = section.right_margin = Cm(2.5)
    # 正文默认字体
    normal = doc.styles["Normal"]
    normal.font.name = BODY_EN
    normal.font.size = Pt(10.5)
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), BODY_CN)

    convert(markdown_text, doc)

    if docx_path is None:
        docx_path = os.path.splitext(markdown_path)[0] + ".docx"
    doc.save(docx_path)
    return docx_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法：python scripts/md_to_docx.py <输入.md> [输出.docx]")
        raise SystemExit(2)
    output = build_document(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(f"[写入] {output}")
