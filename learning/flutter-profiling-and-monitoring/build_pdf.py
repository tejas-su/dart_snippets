"""Combine the profiling course markdown into one print-ready HTML file.

Usage: python build_course_pdf.py <course_dir> <out_html>
"""
import re
import sys
from pathlib import Path

import markdown

ORDER = [
    "README.md",
    "01-big-picture.md",
    "02-devtools-tour.md",
    "03-performance-tab.md",
    "04-rebuilds.md",
    "05-memory.md",
    "06-cpu-profiler.md",
    "07-network-and-app-size.md",
    "08-monitoring-in-production.md",
    "cheat-sheet.md",
    "answers.md",
]



def file_id(name: str) -> str:
    return Path(name).stem


def github_slug(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def rewrite_links(md: str, current: str) -> str:
    def repl(m: re.Match) -> str:
        label, target = m.group(1), m.group(2)
        if target.startswith(("http://", "https://")):
            return m.group(0)
        path, _, anchor = target.partition("#")
        if path == "":
            return f"[{label}](#{file_id(current)}--{anchor})"
        if path in ORDER:
            fid = file_id(path)
            return f"[{label}](#{fid}--{anchor})" if anchor else f"[{label}](#{fid})"
        # A link out of the course (repo docs, package READMEs): plain text.
        return label

    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", repl, md)


def strip_nav(md: str) -> str:
    lines = md.splitlines()
    return "\n".join(
        l for l in lines if not re.match(r"^\[(←|Course home)", l.strip())
    )


def render(name: str, course_dir: Path) -> str:
    md = (course_dir / name).read_text(encoding="utf-8")
    md = rewrite_links(strip_nav(md), name)
    fid = file_id(name)
    converter = markdown.Markdown(
        extensions=["tables", "fenced_code", "toc", "sane_lists"],
        extension_configs={
            "toc": {"slugify": lambda value, sep: f"{fid}--{github_slug(value)}"}
        },
    )
    body = converter.convert(md)
    return f'<section class="chapter" id="{fid}">\n{body}\n</section>'


CSS = """
@page { size: A4; margin: 16mm 14mm 18mm 14mm; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", "Segoe UI Emoji", Arial, sans-serif; font-size: 10.2pt;
       line-height: 1.5; color: #1d2530; }
.cover { height: 250mm; display: flex; flex-direction: column; justify-content: center;
         page-break-after: always; border-left: 6px solid #1f6f78; padding-left: 14mm; }
.cover h1 { font-size: 30pt; margin: 0 0 6mm; color: #12343b; border: none; }
.cover p { font-size: 13pt; color: #4a5866; margin: 0 0 3mm; }
.toc { page-break-after: always; }
.toc h2 { border: none; }
.toc ol { font-size: 12pt; line-height: 2; }
.toc a { color: #1f6f78; text-decoration: none; }
.chapter { page-break-before: always; }
h1 { font-size: 20pt; color: #12343b; border-bottom: 2px solid #1f6f78; padding-bottom: 2mm; }
h2 { font-size: 14.5pt; color: #12343b; margin-top: 7mm; border-bottom: 1px solid #d5dde3;
     padding-bottom: 1mm; }
h3 { font-size: 12pt; color: #1f6f78; margin-top: 6mm; }
h1, h2, h3 { page-break-after: avoid; }
a { color: #1f6f78; }
code { font-family: Consolas, "Cascadia Mono", monospace; font-size: 9pt; background: #eef2f4;
       padding: 0 3px; border-radius: 3px; }
pre { font-family: Consolas, "Cascadia Mono", monospace; font-size: 7.8pt; line-height: 1.35;
      background: #f5f7f8; border: 1px solid #dde3e7; border-radius: 4px; padding: 3mm;
      overflow: hidden; page-break-inside: avoid; white-space: pre; }
pre code { background: none; padding: 0; font-size: inherit; }
table { border-collapse: collapse; width: 100%; margin: 3mm 0; font-size: 9.2pt;
        page-break-inside: avoid; }
th, td { border: 1px solid #d5dde3; padding: 1.6mm 2mm; vertical-align: top; text-align: left; }
th { background: #e6eff0; }
blockquote { margin: 3mm 0; padding: 2mm 4mm; background: #f0f7f7; border-left: 4px solid #1f6f78;
             page-break-inside: avoid; }
blockquote p { margin: 1mm 0; }
hr { border: none; border-top: 1px solid #d5dde3; margin: 6mm 0; }
"""

TOC_ITEMS = [
    ("README", "Start here"),
    ("01-big-picture", "Lesson 1 · The big picture"),
    ("02-devtools-tour", "Lesson 2 · A tour of DevTools"),
    ("03-performance-tab", "Lesson 3 · Finding a slow frame"),
    ("04-rebuilds", "Lesson 4 · Rebuilds"),
    ("05-memory", "Lesson 5 · Memory and memory leaks"),
    ("06-cpu-profiler", "Lesson 6 · The CPU Profiler"),
    ("07-network-and-app-size", "Lesson 7 · Network & app size"),
    ("08-monitoring-in-production", "Lesson 8 · Monitoring in production"),
    ("cheat-sheet", "Cheat sheet"),
    ("answers", "Answer key"),
]


def main() -> None:
    course_dir, out_html = Path(sys.argv[1]), Path(sys.argv[2])
    chapters = "\n".join(render(n, course_dir) for n in ORDER)
    toc = "\n".join(f'<li><a href="#{fid}">{title}</a></li>' for fid, title in TOC_ITEMS)
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Flutter Profiling &amp; Monitoring: A Beginner's Course</title>
<style>{CSS}</style></head><body>
<div class="cover">
  <h1>Flutter Profiling &amp; Monitoring</h1>
  <p>A beginner's course with worked examples</p>
  <p>DevTools · rebuilds · memory leaks · CPU profiling · network · app size · crash reporting</p>
</div>
<div class="toc"><h2>Contents</h2><ol>{toc}</ol></div>
{chapters}
</body></html>"""
    out_html.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
