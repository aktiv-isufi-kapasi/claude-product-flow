"""Shared helpers for the aktiv-seo scripts (standard library only, Python 3.9+).

Part of aktiv-seo-core. These helpers never write to the audited site or to
the user's source code; HTTP requests are GET/HEAD, plus one read-only
JSON-RPC version call when explicitly enabled.
"""
from __future__ import annotations

import gzip
import json
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from html.parser import HTMLParser

SUPPORTED_MAJORS = (17, 18, 19, 20)
USER_AGENT = "Mozilla/5.0 (compatible; odoo-seo-audit/1.0; +report-only)"
MAX_BYTES = 6 * 1024 * 1024

SEVERITIES = ("Critical", "High", "Medium", "Low", "Info")


def eprint(*args):
    print(*args, file=sys.stderr)


def finding(fid, severity, message, evidence=None, versions=None, fix=None, ref=None):
    """Build one finding dict with a stable id."""
    assert severity in SEVERITIES, severity
    out = {"id": fid, "severity": severity, "message": message}
    if evidence is not None:
        out["evidence"] = evidence
    if versions:
        out["applies_to"] = versions
    if fix:
        out["fix"] = fix
    if ref:
        out["ref"] = ref
    return out


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


_OPENER = None


def _opener(insecure=False):
    global _OPENER
    if _OPENER is None or insecure:
        ctx = ssl.create_default_context()
        if insecure:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        handlers = [_NoRedirect(), urllib.request.HTTPSHandler(context=ctx), urllib.request.ProxyHandler()]
        op = urllib.request.build_opener(*handlers)
        if insecure:
            return op
        _OPENER = op
    return _OPENER


class Resp:
    def __init__(self, url, status, headers, body, error=None, elapsed=0.0):
        self.url = url
        self.status = status
        self.headers = headers or {}
        self.body = body or b""
        self.error = error
        self.elapsed = elapsed

    @property
    def text(self):
        ctype = self.headers.get("content-type", "")
        m = re.search(r"charset=([\w-]+)", ctype, re.I)
        enc = m.group(1) if m else "utf-8"
        try:
            return self.body.decode(enc, errors="replace")
        except LookupError:
            return self.body.decode("utf-8", errors="replace")

    @property
    def location(self):
        return self.headers.get("location")

    def as_dict(self):
        return {"url": self.url, "status": self.status, "location": self.location,
                "content_type": self.headers.get("content-type"), "error": self.error,
                "bytes": len(self.body), "elapsed_s": round(self.elapsed, 3)}


def fetch(url, method="GET", data=None, headers=None, timeout=20, max_bytes=MAX_BYTES, insecure=False):
    """One HTTP request, no redirect following. Returns Resp (never raises)."""
    hdrs = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, deflate",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    t0 = time.time()
    try:
        r = _opener(insecure).open(req, timeout=timeout)
        status, rh, raw = r.status, r.headers, r.read(max_bytes + 1)
    except urllib.error.HTTPError as e:
        status, rh = e.code, e.headers
        try:
            raw = e.read(max_bytes + 1)
        except Exception:  # pragma: no cover
            raw = b""
    except Exception as e:  # network, TLS, timeout
        return Resp(url, None, {}, b"", error=f"{type(e).__name__}: {e}", elapsed=time.time() - t0)
    headers_l = {k.lower(): v for k, v in (rh.items() if rh else [])}
    enc = headers_l.get("content-encoding", "")
    try:
        if "gzip" in enc:
            raw = gzip.decompress(raw)
        elif "deflate" in enc:
            raw = zlib.decompress(raw)
    except Exception:
        pass
    return Resp(url, status, headers_l, raw[:max_bytes], elapsed=time.time() - t0)


def follow(url, max_hops=6, **kw):
    """Follow redirects manually; return (final Resp, hops list)."""
    hops = []
    cur = url
    for _ in range(max_hops + 1):
        r = fetch(cur, **kw)
        hops.append({"url": cur, "status": r.status, "location": r.location, "error": r.error})
        if r.status in (301, 302, 303, 307, 308) and r.location:
            cur = urllib.parse.urljoin(cur, r.location)
            continue
        return r, hops
    return r, hops


def jsonrpc(url, params=None, timeout=20, insecure=False):
    body = json.dumps({"jsonrpc": "2.0", "method": "call", "params": params or {}, "id": 1}).encode()
    r = fetch(url, method="POST", data=body, headers={"Content-Type": "application/json",
              "Accept": "application/json"}, timeout=timeout, insecure=insecure)
    try:
        return r, json.loads(r.text)
    except Exception:
        return r, None


# ---------------------------------------------------------------- HTML parsing
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
             "param", "source", "track", "wbr"}


class PageParser(HTMLParser):
    """Collect the SEO-relevant parts of one HTML page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = None
        self._in_title = False
        self.metas = []          # list of dict attrs
        self.links = []          # <link> attrs
        self.anchors = []        # (href, rel, text)
        self.imgs = []           # attrs + order + in_main flag
        self.scripts_ld = []     # raw JSON-LD strings
        self._in_ld = False
        self._ld_buf = []
        self.itemtypes = []      # microdata itemtype values
        self.h1 = []
        self._in_h1 = False
        self._h1_buf = []
        self._a_stack = []
        self.html_lang = None
        self._main_depth = 0     # inside #wrap / <main>
        self._depth = 0
        self._main_start_depth = None
        self.body_text_len = 0
        self._skip_text = 0

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v if v is not None else "") for k, v in attrs}
        void = tag in VOID_TAGS
        if not void:
            self._depth += 1
        if tag == "html":
            self.html_lang = a.get("lang")
        if tag in ("script", "style", "noscript"):
            self._skip_text += 1
        if tag == "title" and self.title is None:
            self._in_title = True
            self.title = ""
        elif tag == "meta":
            self.metas.append(a)
        elif tag == "link":
            self.links.append(a)
        elif tag == "a":
            self._a_stack.append([a.get("href"), a.get("rel", ""), ""])
        elif tag == "img":
            a = dict(a)
            a["_order"] = len(self.imgs)
            a["_in_main"] = self._main_start_depth is not None
            self.imgs.append(a)
        elif tag == "script" and "ld+json" in a.get("type", "").lower():
            self._in_ld = True
            self._ld_buf = []
        elif tag == "h1":
            self._in_h1 = True
            self._h1_buf = []
        if "itemtype" in a:
            self.itemtypes.append(a.get("itemtype"))
        if not void and self._main_start_depth is None and (tag == "main" or a.get("id") == "wrap"):
            self._main_start_depth = self._depth

    def handle_startendtag(self, tag, attrs):
        # <img ... /> style: same as a start tag; void tags never change depth
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        if tag in ("script", "style", "noscript") and self._skip_text:
            self._skip_text -= 1
        if tag == "title":
            self._in_title = False
        elif tag == "a" and self._a_stack:
            href, rel, text = self._a_stack.pop()
            self.anchors.append({"href": href, "rel": rel, "text": text.strip()[:120]})
        elif tag == "script" and self._in_ld:
            self._in_ld = False
            self.scripts_ld.append("".join(self._ld_buf))
        elif tag == "h1" and self._in_h1:
            self._in_h1 = False
            self.h1.append(re.sub(r"\s+", " ", "".join(self._h1_buf)).strip())
        if self._main_start_depth is not None and self._depth == self._main_start_depth:
            self._main_start_depth = None
        self._depth -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_ld:
            self._ld_buf.append(data)
        if self._in_h1:
            self._h1_buf.append(data)
        if self._a_stack:
            self._a_stack[-1][2] += data
        if not self._skip_text:
            self.body_text_len += len(data.strip())

    # convenience -----------------------------------------------------------
    def meta(self, name=None, prop=None):
        out = []
        for m in self.metas:
            if name and m.get("name", "").lower() == name:
                out.append(m.get("content", ""))
            if prop and m.get("property", "").lower() == prop:
                out.append(m.get("content", ""))
        return out

    def link_rel(self, rel):
        return [l for l in self.links if rel in l.get("rel", "").lower().split()]

    def canonical(self):
        c = self.link_rel("canonical")
        return [x.get("href") for x in c]

    def hreflangs(self):
        return [{"hreflang": l.get("hreflang"), "href": l.get("href")}
                for l in self.link_rel("alternate") if l.get("hreflang")]

    def jsonld(self):
        out = []
        for raw in self.scripts_ld:
            try:
                out.append(json.loads(raw))
            except Exception as e:
                out.append({"_invalid_json": str(e), "_raw_head": raw.strip()[:200]})
        return out


def parse_page(html_text):
    p = PageParser()
    try:
        p.feed(html_text)
        p.close()
    except Exception as e:  # malformed HTML should not stop an audit
        eprint(f"warning: HTML parse issue: {e}")
    return p


def jsonld_types(blocks):
    """Flatten @type values from JSON-LD blocks (handles @graph and nesting)."""
    types = []

    def walk(node, depth=0):
        if depth > 8:
            return
        if isinstance(node, dict):
            t = node.get("@type")
            if isinstance(t, list):
                types.extend(str(x) for x in t)
            elif t:
                types.append(str(t))
            for k, v in node.items():
                if k != "@type":
                    walk(v, depth + 1)
        elif isinstance(node, list):
            for x in node:
                walk(x, depth + 1)

    for b in blocks:
        walk(b)
    return types


def find_nodes(blocks, type_name):
    found = []

    def walk(node, depth=0):
        if depth > 8:
            return
        if isinstance(node, dict):
            t = node.get("@type")
            ts = t if isinstance(t, list) else [t]
            if type_name in ts:
                found.append(node)
            for v in node.values():
                walk(v, depth + 1)
        elif isinstance(node, list):
            for x in node:
                walk(x, depth + 1)

    for b in blocks:
        walk(b)
    return found


# ---------------------------------------------------------------- versions
VERSION_RE = re.compile(r"version_info\s*=\s*\(\s*(?:'saas~)?(\d+)\s*,\s*(\d+)")


def major_from_release_py(text):
    m = VERSION_RE.search(text)
    if not m:
        m = re.search(r"version_info\s*=\s*\(\s*'saas~(\d+)\.(\d+)'", text)
    if m:
        return int(m.group(1)), int(m.group(2))
    return None


def check_major(major):
    if major not in SUPPORTED_MAJORS:
        eprint(f"warning: Odoo {major} is outside the verified range 17-20; Odoo-specific rules may not apply.")


def dump(obj, as_json=True):
    if as_json:
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    else:
        print(obj)
