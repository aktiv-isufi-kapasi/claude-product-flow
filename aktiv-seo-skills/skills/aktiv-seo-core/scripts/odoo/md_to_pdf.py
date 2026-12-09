#!/usr/bin/env python3
"""Render aktiv-seo Markdown reports (REPORT.md, ACTION-PLAN.md, ...) as A4 PDF.
Standard library only; prints with a local headless Chrome/Chromium, or with
wkhtmltopdf when no Chrome is found.

Usage:
  python3 md_to_pdf.py REPORT.md                      # -> REPORT.pdf next to it
  python3 md_to_pdf.py REPORT.md -o client-report.pdf
  python3 md_to_pdf.py ./odoo-seo-reports/<host>-<date>/   # every REPORT.md and ACTION-PLAN.md below it
  options: [--engine auto|chrome|wkhtmltopdf] [--paper A4|Letter] [--keep-html]

Markdown supported: headings, paragraphs, bold/italic/strike, inline code,
fenced code, pipe tables (with alignment), nested lists, blockquotes, rules,
links and local images. Raw HTML in the Markdown is escaped, never rendered,
and the page is printed with scripts and remote loads blocked (reports quote
fetched, untrusted content). Lines that start with `**Label:**` start a new
line, so report header blocks keep their layout.

Chrome lookup: $ODOO_SEO_CHROME, then google-chrome / chromium on PATH, the
macOS app, then Playwright's Chromium in ~/.cache/ms-playwright.
Prints one JSON object per input: input, output, engine, pages, bytes.
"""
from __future__ import annotations

import argparse
import glob
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# ---------------------------------------------------------------- inline ---

_TOK = "\x02{}\x03"
_TOK_RE = re.compile("\x02(\\d+)\x03")
_SAFE_URL = re.compile(r"^(https?:|mailto:|#|[^:]*$)", re.I)


class Inline:
    """Inline Markdown -> HTML. Code spans, escapes and links are stashed as
    tokens first so emphasis rules never touch them."""

    def __init__(self):
        self.store: list[str] = []

    def _stash(self, s: str) -> str:
        self.store.append(s)
        return _TOK.format(len(self.store) - 1)

    def _restore(self, s: str) -> str:
        while _TOK_RE.search(s):
            s = _TOK_RE.sub(lambda m: self.store[int(m.group(1))], s)
        return s

    @staticmethod
    def _url(u: str) -> str:
        u = u.strip()
        return html.escape(u, quote=True) if _SAFE_URL.match(u) else "#"

    def render(self, text: str) -> str:
        e = html.escape
        # code spans (`x`, ``x ` y``)
        text = re.sub(r"(`+)(.+?)(?<!`)\1(?!`)",
                      lambda m: self._stash("<code>%s</code>" % e(m.group(2).strip() if m.group(2).strip() else m.group(2))),
                      text, flags=re.S)
        # backslash escapes
        text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|<>~])", lambda m: self._stash(e(m.group(1))), text)
        # autolinks
        text = re.sub(r"<((?:https?://|mailto:)[^>\s]+)>",
                      lambda m: self._stash('<a href="%s">%s</a>' % (self._url(m.group(1)), e(m.group(1)))), text)
        # images, then links (link text may hold emphasis)
        text = re.sub(r'!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+"([^"]*)")?\s*\)',
                      lambda m: self._stash('<img src="%s" alt="%s"%s>' % (
                          self._url(m.group(2)), e(m.group(1)),
                          ' title="%s"' % e(m.group(3)) if m.group(3) else "")), text)
        text = re.sub(r'\[((?:[^\[\]]|\[[^\]]*\])+)\]\(\s*<?([^)\s>]+)>?(?:\s+"([^"]*)")?\s*\)',
                      lambda m: self._stash('<a href="%s">%s</a>' % (
                          self._url(m.group(2)), self.render(m.group(1)))), text)
        text = e(text, quote=False)
        text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", text, flags=re.S)
        text = re.sub(r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)", r"<strong>\1</strong>", text, flags=re.S)
        text = re.sub(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<em>\1</em>", text, flags=re.S)
        text = re.sub(r"(?<![\w_])_(?=[^\s_])(.+?)(?<=[^\s_])_(?![\w_])", r"<em>\1</em>", text, flags=re.S)
        text = re.sub(r"~~(?=\S)(.+?)(?<=\S)~~", r"<del>\1</del>", text, flags=re.S)
        return self._restore(text)


# ----------------------------------------------------------------- blocks ---

FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([^`\s]*)[^`]*$")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")
HR = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
LIST = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])(\s+|$)")
QUOTE = re.compile(r"^\s{0,3}>\s?")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?\s*$")
LABEL_LINE = re.compile(r"^\*\*[^*]+?(:\*\*|\*\*:)")
SEVERITY = ("critical", "high", "medium", "low", "info")
BADGES = {"pass", "ok", "warn", "fail", "critical", "high", "medium", "low", "info", "n/a"}


def split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells, cur, tick = [], "", 0
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur += "\\|"
            i += 2
            continue
        if c == "`":
            n = len(s[i:]) - len(s[i:].lstrip("`"))
            tick = 0 if tick == n else (n if tick == 0 else tick)
            cur += "`" * n
            i += n
            continue
        if c == "|" and not tick:
            cells.append(cur.strip())
            cur = ""
        else:
            cur += c
        i += 1
    cells.append(cur.strip())
    return cells


def slug(text: str, used: dict) -> str:
    s = re.sub(r"<[^>]+>", "", text)
    s = re.sub(r"[^\w\s-]", "", html.unescape(s).lower()).strip()
    s = re.sub(r"[\s]+", "-", s) or "section"
    n = used.get(s, 0)
    used[s] = n + 1
    return s if n == 0 else "%s-%d" % (s, n)


class Blocks:
    def __init__(self):
        self.inline = Inline()
        self.ids: dict = {}
        self.title = ""

    def starts_block(self, lines, i) -> bool:
        ln = lines[i]
        return bool(FENCE.match(ln) or HEADING.match(ln) or HR.match(ln) or QUOTE.match(ln)
                    or LIST.match(ln) and LIST.match(ln).group(3)
                    or ("|" in ln and i + 1 < len(lines) and TABLE_SEP.match(lines[i + 1])))

    def render(self, lines: list[str], tight: bool = False) -> str:
        out, i, n = [], 0, len(lines)
        while i < n:
            ln = lines[i]
            if not ln.strip():
                i += 1
                continue
            m = FENCE.match(ln)
            if m:
                indent, fence, lang = len(m.group(1)), m.group(2), m.group(3)
                body, i = [], i + 1
                while i < n:
                    c = lines[i]
                    if c.strip().startswith(fence[0] * len(fence)) and not c.strip().strip(fence[0]):
                        i += 1
                        break
                    strip = min(indent, len(c) - len(c.lstrip(" ")))
                    body.append(c[strip:])
                    i += 1
                cls = ' class="lang-%s"' % html.escape(lang) if lang else ""
                out.append("<pre%s><code>%s</code></pre>" % (cls, html.escape("\n".join(body))))
                continue
            m = HEADING.match(ln)
            if m:
                level, raw = len(m.group(1)), m.group(2)
                content = self.inline.render(raw)
                plain = html.unescape(re.sub(r"<[^>]+>", "", content))
                if level == 1 and not self.title:
                    self.title = plain
                classes = []
                word = plain.strip().split(" ", 1)[0].lower() if plain.strip() else ""
                if level == 2 and word in SEVERITY:
                    classes.append("sev sev-" + word)
                cls = ' class="%s"' % " ".join(classes) if classes else ""
                out.append('<h%d id="%s"%s>%s</h%d>' % (level, slug(content, self.ids), cls, content, level))
                i += 1
                continue
            if HR.match(ln):
                out.append("<hr>")
                i += 1
                continue
            if "|" in ln and i + 1 < n and TABLE_SEP.match(lines[i + 1]):
                head = split_row(ln)
                aligns = []
                for c in split_row(lines[i + 1]):
                    c = c.strip()
                    aligns.append("center" if c.startswith(":") and c.endswith(":")
                                  else "right" if c.endswith(":") else "left" if c.startswith(":") else "")
                i += 2
                rows = []
                while i < n and lines[i].strip() and "|" in lines[i]:
                    rows.append(split_row(lines[i]))
                    i += 1
                out.append(self.table(head, aligns, rows))
                continue
            if QUOTE.match(ln):
                body = []
                while i < n and lines[i].strip() and (QUOTE.match(lines[i]) or not self.starts_block(lines, i)):
                    body.append(QUOTE.sub("", lines[i], count=1))
                    i += 1
                out.append("<blockquote>%s</blockquote>" % self.render(body))
                continue
            m = LIST.match(ln)
            if m and m.group(3):
                html_list, i = self.list(lines, i)
                out.append(html_list)
                continue
            # paragraph
            para = [ln]
            i += 1
            while i < n and lines[i].strip() and not self.starts_block(lines, i):
                para.append(lines[i])
                i += 1
            out.append(self.paragraph(para, tight))
        return "\n".join(out)

    def paragraph(self, para: list[str], tight: bool) -> str:
        # Render the paragraph as one string so emphasis may span lines;
        # \x04 marks a hard break (two trailing spaces, '\', or a **Label:** next line).
        parts = []
        for k, raw in enumerate(para):
            p = raw.strip()
            last = k == len(para) - 1
            hard = not last and (raw.endswith("  ") or p.endswith("\\") or bool(LABEL_LINE.match(para[k + 1].strip())))
            if not last and p.endswith("\\"):
                p = p[:-1].rstrip()
            parts.append(p + ("\x04" if hard else ""))
        body = self.inline.render("\n".join(parts)).replace("\x04\n", "<br>\n")
        return body if tight else "<p>%s</p>" % body

    def list(self, lines: list[str], i: int):
        first = LIST.match(lines[i])
        base = len(first.group(1))
        ordered = first.group(2)[0].isdigit()
        start = int(re.match(r"\d+", first.group(2)).group(0)) if ordered else 1
        items, loose, n = [], False, len(lines)
        while i < n:
            m = LIST.match(lines[i])
            if not m or not m.group(3) or len(m.group(1)) != base or m.group(2)[0].isdigit() != ordered:
                break
            content_indent = len(m.group(0)) if lines[i][len(m.group(0)):].strip() else len(m.group(1)) + len(m.group(2)) + 1
            body = [lines[i][len(m.group(0)):]]
            i += 1
            blank_run = 0
            in_fence = None
            while i < n:
                ln = lines[i]
                if in_fence is not None:
                    body.append(ln[min(content_indent, len(ln) - len(ln.lstrip(" "))):])
                    if ln.strip().startswith(in_fence):
                        in_fence = None
                    i += 1
                    continue
                if not ln.strip():
                    blank_run += 1
                    body.append("")
                    i += 1
                    continue
                ind = len(ln) - len(ln.lstrip(" "))
                if ind >= content_indent:
                    if blank_run and body[:-blank_run] and not LIST.match(ln[content_indent:]):
                        loose = True
                    blank_run = 0
                    stripped = ln[content_indent:]
                    fm = FENCE.match(stripped)
                    if fm:
                        in_fence = fm.group(2)[0] * len(fm.group(2))
                    body.append(stripped)
                    i += 1
                    continue
                if blank_run == 0 and not self.starts_block(lines, i):
                    body.append(ln.strip())  # lazy continuation
                    i += 1
                    continue
                break
            if blank_run:
                nm = LIST.match(lines[i]) if i < n else None
                if nm and nm.group(3) and len(nm.group(1)) == base:
                    loose = True
                while body and not body[-1].strip():
                    body.pop()
            items.append(body)
        tag = "ol" if ordered else "ul"
        attr = ' start="%d"' % start if ordered and start != 1 else ""
        lis = "".join("<li>%s</li>\n" % self.render(b, tight=not loose) for b in items)
        return "<%s%s>\n%s</%s>" % (tag, attr, lis, tag), i

    def table(self, head, aligns, rows) -> str:
        width = len(head)

        def cell(tag, txt, k):
            a = aligns[k] if k < len(aligns) and aligns[k] else ""
            style = ' style="text-align:%s"' % a if a else ""
            content = self.inline.render(txt)
            plain = html.unescape(re.sub(r"<[^>]+>", "", content)).strip().lower()
            if tag == "td" and plain in BADGES:
                content = '<span class="badge b-%s">%s</span>' % (re.sub(r"\W", "", plain), content)
            return "<%s%s>%s</%s>" % (tag, style, content, tag)

        thead = "<tr>%s</tr>" % "".join(cell("th", h, k) for k, h in enumerate(head))
        body = []
        for r in rows:
            r = (r + [""] * width)[:width]
            body.append("<tr>%s</tr>" % "".join(cell("td", c, k) for k, c in enumerate(r)))
        return '<table>\n<thead>%s</thead>\n<tbody>\n%s\n</tbody>\n</table>' % (thead, "\n".join(body))


# ------------------------------------------------------------------- page ---

CSS = r"""
@page { size: %(paper)s; margin: 16mm 14mm 18mm 14mm;
  @bottom-left { content: "%(footer)s"; font: 8pt/1.2 %(font)s; color: #6b7280; }
  @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 8pt/1.2 %(font)s; color: #6b7280; } }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font: 10pt/1.5 %(font)s; color: #1f2937; margin: 0; }
h1 { font-size: 20pt; line-height: 1.2; color: #111827; margin: 0 0 10pt; padding-bottom: 6pt; border-bottom: 3px solid #714b67; }
h2 { font-size: 14pt; color: #111827; margin: 18pt 0 6pt; padding-bottom: 3pt; border-bottom: 1px solid #e5e7eb; }
h3 { font-size: 11.5pt; color: #111827; margin: 14pt 0 4pt; }
h4, h5, h6 { font-size: 10.5pt; margin: 10pt 0 4pt; }
h1, h2, h3, h4 { break-after: avoid; page-break-after: avoid; }
h2.sev { padding: 4pt 8pt; border: 0; border-left: 5px solid; border-radius: 3px; }
h2.sev-critical { background: #fde8e8; border-color: #b91c1c; color: #7f1d1d; }
h2.sev-high { background: #fff1e6; border-color: #ea580c; color: #7c2d12; }
h2.sev-medium { background: #fef9e7; border-color: #ca8a04; color: #713f12; }
h2.sev-low { background: #eaf2fd; border-color: #2563eb; color: #1e3a8a; }
h2.sev-info { background: #f3f4f6; border-color: #6b7280; color: #374151; }
p { margin: 0 0 7pt; orphans: 3; widows: 3; }
a { color: #714b67; text-decoration: none; }
strong { color: #111827; }
code { font: 8.6pt/1.4 %(mono)s; background: #f3f4f6; border-radius: 3px; padding: 0 1.5pt; overflow-wrap: anywhere; }
pre { background: #f8f9fb; border: 1px solid #e5e7eb; border-left: 3px solid #714b67; border-radius: 4px;
  padding: 6pt 8pt; margin: 4pt 0 8pt; font-size: 8.3pt; line-height: 1.4; white-space: pre-wrap; overflow-wrap: anywhere; break-inside: avoid; }
pre code { background: none; padding: 0; font-size: inherit; line-height: inherit; }
ul, ol { margin: 0 0 7pt; padding-left: 16pt; }
li { margin: 1.5pt 0; }
li > p { margin: 0 0 3pt; }
li > pre, li > ul, li > ol, li > table { margin-top: 3pt; }
blockquote { margin: 0 0 8pt; padding: 4pt 10pt; border-left: 3px solid #d1d5db; color: #4b5563; background: #fafafa; }
hr { border: 0; border-top: 1px solid #e5e7eb; margin: 12pt 0; }
table { border-collapse: collapse; width: 100%%; margin: 4pt 0 10pt; font-size: 8.6pt; line-height: 1.4; }
thead { display: table-header-group; }
tr { break-inside: avoid; page-break-inside: avoid; }
th { background: #714b67; color: #fff; text-align: left; font-weight: 600; padding: 4pt 6pt; }
td { border-bottom: 1px solid #e5e7eb; padding: 4pt 6pt; vertical-align: top; overflow-wrap: anywhere; }
tbody tr:nth-child(even) td { background: #fafafb; }
th code { background: rgba(255,255,255,.18); color: #fff; }
td code { font-size: 8pt; }
img { max-width: 100%%; height: auto; border: 1px solid #e5e7eb; }
.badge { display: inline-block; padding: 0 5pt; border-radius: 8pt; font-size: 7.8pt; font-weight: 700;
  text-transform: uppercase; letter-spacing: .3pt; white-space: nowrap; }
.badge strong { color: inherit; }
.b-pass, .b-ok { background: #dcfce7; color: #166534; }
.b-warn, .b-medium { background: #fef3c7; color: #92400e; }
.b-fail, .b-critical { background: #fee2e2; color: #991b1b; }
.b-high { background: #ffedd5; color: #9a3412; }
.b-low { background: #dbeafe; color: #1e40af; }
.b-info, .b-na { background: #f3f4f6; color: #374151; }
"""

FONT = '"Inter", "Segoe UI", "Helvetica Neue", "Liberation Sans", "DejaVu Sans", Arial, sans-serif'
MONO = '"JetBrains Mono", "DejaVu Sans Mono", "Liberation Mono", Menlo, Consolas, monospace'


def css_string(s: str) -> str:
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return s[:110] + ("…" if len(s) > 110 else "")


def build_html(md_text: str, base_dir: Path, paper: str) -> tuple[str, str]:
    md_text = md_text.replace("\r\n", "\n").replace("\t", "    ")
    if md_text.startswith("\ufeff"):
        md_text = md_text[1:]
    b = Blocks()
    body = b.render(md_text.split("\n"))
    title = b.title or "SEO report"
    css = CSS % {"paper": paper, "footer": css_string(title), "font": FONT, "mono": MONO}
    csp = "default-src 'none'; style-src 'unsafe-inline'; img-src file: data:; font-src file: data:"
    doc = ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">\n'
           '<meta http-equiv="Content-Security-Policy" content="%s">\n'
           '<base href="%s">\n<title>%s</title>\n<style>%s</style>\n</head>\n<body>\n%s\n</body></html>\n'
           % (csp, html.escape(base_dir.resolve().as_uri() + "/"), html.escape(title), css, body))
    return doc, title


# ---------------------------------------------------------------- engines ---

def find_chrome() -> str | None:
    env = os.environ.get("ODOO_SEO_CHROME")
    if env and Path(env).exists():
        return env
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge"):
        p = shutil.which(name)
        if p:
            return p
    for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              "/Applications/Chromium.app/Contents/MacOS/Chromium"):
        if Path(p).exists():
            return p
    hits = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-*/chrome")))
    return hits[-1] if hits else None


def print_chrome(chrome: str, html_path: Path, out: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="md2pdf-profile-") as prof:
        cmd = [chrome, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
               "--disable-extensions", "--disable-background-networking", "--disable-sync",
               "--user-data-dir=" + prof, "--no-pdf-header-footer", "--generate-pdf-document-outline",
               "--print-to-pdf=" + str(out), html_path.resolve().as_uri()]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if not out.exists() or out.stat().st_size == 0:
            raise RuntimeError("chrome failed (exit %s): %s" % (r.returncode, (r.stderr or r.stdout)[-800:]))


def print_wkhtmltopdf(html_path: Path, out: Path, paper: str) -> None:
    exe = shutil.which("wkhtmltopdf")
    if not exe:
        raise RuntimeError("wkhtmltopdf not found")
    cmd = [exe, "-q", "--enable-local-file-access", "--disable-javascript", "--outline",
           "--page-size", paper, "-T", "16mm", "-B", "18mm", "-L", "14mm", "-R", "14mm",
           "--footer-right", "Page [page] of [topage]", "--footer-font-size", "7",
           str(html_path), str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError("wkhtmltopdf failed (exit %s): %s" % (r.returncode, (r.stderr or r.stdout)[-800:]))


def page_count(pdf: Path) -> int | None:
    data = pdf.read_bytes()
    n = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", data))
    return n or None


def convert(src: Path, out: Path, engine: str, paper: str, keep_html: bool) -> dict:
    doc, title = build_html(src.read_text(encoding="utf-8"), src.parent, paper)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="md2pdf-") as tmp:
        html_path = Path(tmp) / (src.stem + ".html")
        html_path.write_text(doc, encoding="utf-8")
        tmp_pdf = Path(tmp) / "out.pdf"
        used, errors = None, []
        chrome = find_chrome() if engine in ("auto", "chrome") else None
        if chrome:
            try:
                print_chrome(chrome, html_path, tmp_pdf)
                used = "chrome"
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
                errors.append(str(exc))
        elif engine == "chrome":
            errors.append("no Chrome/Chromium found (set ODOO_SEO_CHROME)")
        if used is None and engine in ("auto", "wkhtmltopdf"):
            try:
                print_wkhtmltopdf(html_path, tmp_pdf, paper)
                used = "wkhtmltopdf"
            except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
                errors.append(str(exc))
        if used is None:
            raise RuntimeError("; ".join(errors) or "no PDF engine available")
        shutil.move(str(tmp_pdf), out)
        if keep_html:
            shutil.copy(html_path, out.with_suffix(".html"))
    return {"input": str(src), "output": str(out), "engine": used, "title": title,
            "pages": page_count(out), "bytes": out.stat().st_size}


def expand(inputs: list[str]) -> list[Path]:
    files = []
    for s in inputs:
        p = Path(s).expanduser()
        if p.is_dir():
            found = sorted(q for q in p.rglob("*.md") if q.name in ("REPORT.md", "ACTION-PLAN.md")
                           and "raw" not in q.relative_to(p).parts)
            files.extend(found)
        elif p.is_file():
            files.append(p)
        else:
            raise SystemExit("not found: %s" % s)
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description="Render Markdown SEO reports as PDF (stdlib + headless Chrome).")
    ap.add_argument("inputs", nargs="+", help="Markdown file(s) or report folder(s)")
    ap.add_argument("-o", "--output", help="output PDF (single input only); default: <input>.pdf")
    ap.add_argument("--engine", choices=("auto", "chrome", "wkhtmltopdf"), default="auto")
    ap.add_argument("--paper", choices=("A4", "Letter"), default="A4")
    ap.add_argument("--keep-html", action="store_true", help="also write the intermediate .html")
    a = ap.parse_args()
    files = expand(a.inputs)
    if not files:
        print(json.dumps({"error": "no REPORT.md / ACTION-PLAN.md found"}))
        return 1
    if a.output and len(files) != 1:
        ap.error("-o needs exactly one input file")
    rc = 0
    for f in files:
        out = Path(a.output).expanduser() if a.output else f.with_suffix(".pdf")
        try:
            res = convert(f, out, a.engine, a.paper, a.keep_html)
        except Exception as exc:  # report and continue with the next file
            res, rc = {"input": str(f), "error": str(exc)}, 1
        print(json.dumps(res, ensure_ascii=False))
    return rc


if __name__ == "__main__":
    sys.exit(main())
