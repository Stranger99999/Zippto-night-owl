"""build_pdf.py — Render report.md to a clean, print-ready report.pdf via headless Edge/Chrome."""

from pathlib import Path
import re
import subprocess
import html

ROOT = Path(__file__).resolve().parent
MD_PATH = ROOT / "report.md"
HTML_PATH = ROOT / "data_clean" / "report.html"
PDF_PATH = ROOT / "report.pdf"

EDGE_PATHS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]


def inline_md(text: str) -> str:
    """Convert inline markdown (bold, italic, code, links) safely to HTML."""
    s = html.escape(text)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    return s


def md_to_html(md: str) -> str:
    """Simple, dependency-free markdown converter tailored for report.md."""
    lines = md.splitlines()
    out = []
    i = 0
    in_ul = False

    def close_ul():
        nonlocal in_ul
        if in_ul:
            out.append("</ul>")
            in_ul = False

    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            close_ul()
            i += 1
            continue
        if line.strip() == "---":
            close_ul()
            # Force clean page break right after Section 1 (1-page CFO memo!)
            if any("SUBJECT:" in l for l in lines[:i]) and not any("page-break" in o for o in out):
                out.append('<div class="page-break"></div>')
            else:
                out.append("<hr>")
            i += 1
            continue
        if line.startswith("### "):
            close_ul()
            out.append(f"<h3>{inline_md(line[4:])}</h3>")
            i += 1
            continue
        if line.startswith("## "):
            close_ul()
            out.append(f"<h2>{inline_md(line[3:])}</h2>")
            i += 1
            continue
        if line.startswith("# "):
            close_ul()
            out.append(f"<h1>{inline_md(line[2:])}</h1>")
            i += 1
            continue
        img_m = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", line.strip())
        if img_m:
            close_ul()
            alt = html.escape(img_m.group(1))
            src = (ROOT / img_m.group(2)).resolve().as_uri()
            out.append(f'<figure><img src="{src}" alt="{alt}"><figcaption>{alt}</figcaption></figure>')
            i += 1
            continue
        if line.startswith("|"):
            close_ul()
            tbl = []
            while i < len(lines) and lines[i].startswith("|"):
                tbl.append(lines[i])
                i += 1
            headers = [c.strip() for c in tbl[0].strip("|").split("|")]
            aligns = []
            if len(tbl) > 1:
                for c in tbl[1].strip("|").split("|"):
                    c = c.strip()
                    if c.startswith(":") and c.endswith(":"):
                        aligns.append("center")
                    elif c.endswith(":"):
                        aligns.append("right")
                    else:
                        aligns.append("left")
            out.append("<table><thead><tr>" + "".join(
                f'<th style="text-align:{aligns[j] if j < len(aligns) else "left"}">{inline_md(h)}</th>'
                for j, h in enumerate(headers)
            ) + "</tr></thead><tbody>")
            for row in tbl[2:]:
                cells = [c.strip() for c in row.strip("|").split("|")]
                out.append("<tr>" + "".join(
                    f'<td style="text-align:{aligns[j] if j < len(aligns) else "left"}">{inline_md(c)}</td>'
                    for j, c in enumerate(cells)
                ) + "</tr>")
            out.append("</tbody></table>")
            continue
        if re.match(r"^(\- |\d+\. )", line):
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            txt = re.sub(r"^(\- |\d+\. )", "", line)
            # Absorb continuation indented lines
            while i + 1 < len(lines) and lines[i + 1].startswith("  "):
                i += 1
                txt += " " + lines[i].strip()
            out.append(f"<li>{inline_md(txt)}</li>")
            i += 1
            continue
        close_ul()
        # Paragraph (preserve markdown hard line breaks ending with two spaces)
        para_parts = [inline_md(lines[i].rstrip()) + ("<br>" if lines[i].endswith("  ") else " ")]
        while i + 1 < len(lines) and lines[i + 1].strip() and not re.match(r"^(#|---|\||\- |\d+\. |!\[)", lines[i + 1]):
            i += 1
            para_parts.append(inline_md(lines[i].rstrip()) + ("<br>" if lines[i].endswith("  ") else " "))
        out.append("<p>" + "".join(para_parts).rstrip() + "</p>")
        i += 1

    close_ul()
    return "\n".join(out)


def main() -> None:
    HTML_PATH.parent.mkdir(exist_ok=True)
    body = md_to_html(MD_PATH.read_text(encoding="utf-8"))
    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Zippto Night Owl — Final Report</title>
<style>
  @page {{ size: A4; margin: 14mm 14mm 14mm 14mm; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; color: #0f172a; font-size: 9.2pt; line-height: 1.42; margin: 0; }}
  h1 {{ font-size: 17pt; color: #0f172a; border-bottom: 2.5px solid #1d4ed8; padding-bottom: 4px; margin: 0 0 8px 0; }}
  h2 {{ font-size: 12.2pt; color: #1e3a8a; margin: 12px 0 5px 0; border-bottom: 1px solid #cbd5e1; padding-bottom: 2px; break-after: avoid; page-break-after: avoid; }}
  h3 {{ font-size: 10pt; color: #0f172a; margin: 9px 0 3px 0; break-after: avoid; page-break-after: avoid; }}
  p {{ margin: 4px 0 6px 0; }}
  ul {{ margin: 4px 0 6px 18px; padding: 0; }}
  li {{ margin-bottom: 3.5px; }}
  code {{ font-family: Consolas, "Courier New", monospace; font-size: 8.3pt; background: #f1f5f9; padding: 1px 3px; border-radius: 3px; }}
  a {{ color: #1d4ed8; text-decoration: none; }}
  table {{ width: 100%; border-collapse: collapse; margin: 6px 0 9px 0; font-size: 7.9pt; page-break-inside: avoid; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 3.5px 5px; vertical-align: top; }}
  th {{ background: #eff6ff; color: #1e3a8a; font-weight: 600; }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  figure {{ margin: 8px 0 10px 0; text-align: center; page-break-inside: avoid; }}
  img {{ max-width: 100%; height: auto; border: 1px solid #e2e8f0; border-radius: 4px; }}
  figcaption {{ font-size: 7.6pt; color: #64748b; margin-top: 2px; }}
  hr {{ border: none; border-top: 1px solid #e2e8f0; margin: 10px 0; }}
  .page-break {{ page-break-after: always; }}
</style>
</head>
<body>
{body}
</body>
</html>"""
    HTML_PATH.write_text(doc, encoding="utf-8")

    browser = next((p for p in EDGE_PATHS if Path(p).exists()), None)
    if not browser:
        raise FileNotFoundError("Could not find Edge or Chrome to print report.pdf")

    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--user-data-dir={ROOT / 'data_clean' / 'edge_tmp'}",
        f"--print-to-pdf={PDF_PATH}",
        HTML_PATH.resolve().as_uri(),
    ]
    subprocess.run(cmd, check=True)
    print(f"DONE build_pdf.py -> {PDF_PATH} ({PDF_PATH.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
