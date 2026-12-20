# -*- coding: utf-8 -*-
"""把 Markdown 转成适合浏览器查看的单文件 HTML（用于快速预览/演示）。

为什么需要：
    这台机器上的 Word 处于“未经授权产品”状态，打开 .docx 会进入受限模式并自动退出；
    浏览器（Edge）不受影响。本脚本把 Markdown 文档转成带样式的单文件 HTML，
    双击或用 Edge 打开即可查看，**不改变原 .docx / .md 交付物**。

用法：
    python scripts/md_to_html.py docs/B算法说明附录.md
    python scripts/md_to_html.py docs/B算法说明附录.md docs/preview/附录.html
"""

from __future__ import annotations

import html
import os
import re
import sys

TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ --accent: #1f3a5f; --border: #d0d7de; --code-bg: #f6f8fa; }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 32px 20px 80px;
    font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
    line-height: 1.75; color: #1f2328; background: #fff;
    font-size: 15px;
  }}
  main {{ max-width: 980px; margin: 0 auto; }}
  h1, h2, h3, h4 {{ color: var(--accent); line-height: 1.35; margin: 1.4em 0 .6em; }}
  h1 {{ font-size: 26px; border-bottom: 2px solid var(--accent); padding-bottom: 10px; }}
  h2 {{ font-size: 21px; border-bottom: 1px solid var(--border); padding-bottom: 6px; margin-top: 2em; }}
  h3 {{ font-size: 17px; }}
  h4 {{ font-size: 15px; }}
  p {{ margin: .6em 0; }}
  a {{ color: #0969da; }}
  table {{
    border-collapse: collapse; width: 100%; margin: 1em 0;
    font-size: 13.5px; display: block; overflow-x: auto;
  }}
  th, td {{ border: 1px solid var(--border); padding: 6px 9px; text-align: left; vertical-align: top; }}
  th {{ background: #eef2f7; font-weight: 600; }}
  tr:nth-child(even) td {{ background: #fbfcfd; }}
  blockquote {{
    margin: .8em 0; padding: .4em 1em; color: #57606a;
    background: #f6f8fa; border-left: 4px solid #c9d1d9;
  }}
  code {{ background: var(--code-bg); padding: .15em .35em; border-radius: 4px;
          font-family: Consolas, "Courier New", monospace; font-size: 13px; color: #b03030; }}
  pre {{ background: var(--code-bg); padding: 12px 14px; border-radius: 6px;
         overflow-x: auto; border: 1px solid var(--border); }}
  pre code {{ color: #1f2328; background: none; padding: 0; }}
  hr {{ border: none; border-top: 1px solid var(--border); margin: 2em 0; }}
  li {{ margin: .25em 0; }}
  .top-note {{ color: #57606a; font-size: 13px; margin-bottom: 1.5em; }}
</style>
</head>
<body>
<main>
<p class="top-note">预览版（由 Markdown 自动生成，仅供查看；正式交付仍用同目录下的 .docx / .md 文件）</p>
{body}
</main>
</body>
</html>
"""

INLINE_CODE = re.compile(r"`([^`]+)`")
BOLD = re.compile(r"\*\*(.+?)\*\*")


def inline(text: str) -> str:
    """处理行内 `代码` 与 **加粗**。"""
    escaped = html.escape(text)
    escaped = INLINE_CODE.sub(lambda m: f"<code>{m.group(1)}</code>", escaped)
    escaped = BOLD.sub(lambda m: f"<strong>{m.group(1)}</strong>", escaped)
    return escaped


def split_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def is_separator(cells: list[str]) -> bool:
    return all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells if cell != "")


def convert(markdown_text: str, title: str) -> str:
    lines = markdown_text.splitlines()
    out: list[str] = []
    index = 0
    n = len(lines)
    while index < n:
        line = lines[index]
        stripped = line.strip()

        if stripped.startswith("```"):
            index += 1
            code_lines = []
            while index < n and not lines[index].strip().startswith("```"):
                code_lines.append(lines[index])
                index += 1
            index += 1
            out.append("<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre>")
            continue

        if not stripped:
            index += 1
            continue

        if re.fullmatch(r"-{3,}|\*{3,}", stripped):
            out.append("<hr>")
            index += 1
            continue

        heading = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if heading:
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
            index += 1
            continue

        if stripped.startswith("|") and stripped.endswith("|"):
            table_lines = []
            while index < n and lines[index].strip().startswith("|"):
                table_lines.append(lines[index])
                index += 1
            rows = [split_table_row(raw) for raw in table_lines]
            rows = [row for row in rows if not is_separator(row)]
            if rows:
                out.append("<table>")
                for row_index, row in enumerate(rows):
                    tag = "th" if row_index == 0 else "td"
                    out.append("<tr>" + "".join(f"<{tag}>{inline(cell)}</{tag}>" for cell in row) + "</tr>")
                out.append("</table>")
            continue

        if stripped.startswith(">"):
            out.append("<blockquote>" + inline(stripped.lstrip(">").strip()) + "</blockquote>")
            index += 1
            continue

        bullet = re.match(r"^[-*+]\s+(.*)$", stripped)
        if bullet:
            items = []
            while index < n:
                match = re.match(r"^[-*+]\s+(.*)$", lines[index].strip())
                if not match:
                    break
                items.append("<li>" + inline(match.group(1)) + "</li>")
                index += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue

        numbered = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if numbered:
            items = []
            while index < n:
                match = re.match(r"^\d+\.\s+(.*)$", lines[index].strip())
                if not match:
                    break
                items.append("<li>" + inline(match.group(1)) + "</li>")
                index += 1
            out.append("<ol>" + "".join(items) + "</ol>")
            continue

        out.append("<p>" + inline(stripped) + "</p>")
        index += 1
    return "\n".join(out)


def build_html(markdown_path: str, html_path: str | None = None) -> str:
    with open(markdown_path, encoding="utf-8") as handle:
        text = handle.read()
    first_line = text.splitlines()[0] if text.splitlines() else "文档预览"
    title = re.sub(r"^#+\s*", "", first_line).strip() or "文档预览"
    document = TEMPLATE.format(title=html.escape(title), body=convert(text, title))
    if html_path is None:
        html_path = os.path.splitext(markdown_path)[0] + ".html"
    directory = os.path.dirname(os.path.abspath(html_path))
    os.makedirs(directory, exist_ok=True)
    with open(html_path, "w", encoding="utf-8") as handle:
        handle.write(document)
    return html_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法：python scripts/md_to_html.py <输入.md> [输出.html]")
        raise SystemExit(2)
    output = build_html(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(f"[写入] {output}")
