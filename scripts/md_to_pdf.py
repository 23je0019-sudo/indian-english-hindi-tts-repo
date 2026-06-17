"""Convert a Markdown report to PDF (pure-Python: markdown + xhtml2pdf).

Usage:
    python scripts/md_to_pdf.py docs/REPORT.md docs/REPORT.pdf
"""
import sys
import markdown
from xhtml2pdf import pisa

CSS = """
@page { size: A4; margin: 1.6cm; }
body { font-family: Helvetica, Arial, sans-serif; font-size: 10pt; color: #1a1a1a; line-height: 1.4; }
h1 { font-size: 18pt; color: #11324d; border-bottom: 2px solid #11324d; padding-bottom: 4px; }
h2 { font-size: 13pt; color: #11324d; margin-top: 16px; }
h3 { font-size: 11pt; color: #244; }
code, pre { font-family: Courier, monospace; font-size: 8pt; background: #f3f4f6; }
pre { padding: 8px; border: 1px solid #ddd; }
table { border-collapse: collapse; width: 100%; }
th, td { border: 1px solid #aaa; padding: 3px 6px; font-size: 9pt; text-align: left; }
th { background: #eef2f6; }
blockquote { color: #444; border-left: 3px solid #11324d; margin-left: 0; padding-left: 10px; }
"""


def main():
    src, dst = sys.argv[1], sys.argv[2]
    md = open(src, encoding="utf-8").read()
    # sanitize glyphs xhtml2pdf's core fonts can't render
    for ch in "│┃├┤┌┐└┘┼╪╬":
        md = md.replace(ch, "|")
    for ch in "─━┄┈":
        md = md.replace(ch, "-")
    repl = {"₹": "Rs ", "–": "-", "—": "-", "’": "'", "‘": "'", "“": '"',
            "”": '"', "→": "->", "▶": ">", "•": "-", "✓": "[x]", "✗": "x",
            "⚠": "!", "⬇": "v", "🤗": "HF", "📄": "", "📝": "", "👋": "",
            "💔": "", "😨": "", "😢": "", "🇮🇳": ""}
    for k, v in repl.items():
        md = md.replace(k, v)
    body = markdown.markdown(md, extensions=["tables", "fenced_code", "sane_lists"])
    html = (f"<html><head><meta charset='utf-8'><style>{CSS}</style></head>"
            f"<body>{body}</body></html>")
    with open(dst, "wb") as f:
        res = pisa.CreatePDF(html, dest=f, encoding="utf-8")
    print("PDF error" if res.err else f"wrote {dst}")


if __name__ == "__main__":
    main()
