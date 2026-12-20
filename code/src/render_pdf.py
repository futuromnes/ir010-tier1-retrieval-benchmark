"""Render a Markdown file to an A4 PDF. Run with /usr/bin/python3 (needs the markdown and playwright packages).

    /usr/bin/python3 src/render_pdf.py review/first_10_for_timing.md /path/to/out.pdf

Fonts: a Devanagari-capable system font is listed for every element, so Hindi renders correctly.
Tables use a fixed layout and wrap long words, so they stay inside the page.
"""
import sys
from pathlib import Path

import markdown
from playwright.sync_api import sync_playwright

CSS = """
@page { size: A4; margin: 16mm 14mm 16mm 14mm; }
* { box-sizing: border-box; }
body { font-family: "Helvetica Neue", "Kohinoor Devanagari", "Devanagari Sangam MN", "Arial Unicode MS", sans-serif;
       font-size: 10.5pt; line-height: 1.45; color: #111; }
h1 { font-size: 17pt; margin: 0 0 8pt 0; }
h2 { font-size: 13pt; margin: 0 0 6pt 0; padding-top: 4pt; border-top: 1.5pt solid #111; page-break-before: always; }
h2:first-of-type { page-break-before: auto; }
p { margin: 0 0 6pt 0; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; margin: 4pt 0 8pt 0; page-break-inside: avoid; }
th, td { border: 0.6pt solid #666; padding: 4pt 5pt; vertical-align: top; text-align: left;
         overflow-wrap: anywhere; word-break: break-word; }
th { background: #eee; }
th:first-child, td:first-child { width: 30%; }
td { min-height: 16pt; }
a { color: #111; overflow-wrap: anywhere; }
"""


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    body = markdown.markdown(src.read_text(encoding="utf-8"), extensions=["tables"])
    html = "<!doctype html><html lang='en'><head><meta charset='utf-8'><style>%s</style></head><body>%s</body></html>" % (CSS, body)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html, wait_until="load")
        page.pdf(path=str(out), format="A4", print_background=True)
        browser.close()
    print("wrote", out)


if __name__ == "__main__":
    main()
