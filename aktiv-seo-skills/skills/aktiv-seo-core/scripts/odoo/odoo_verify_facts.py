#!/usr/bin/env python3
"""Re-verify the Odoo SEO version facts against the user's own Community source.

The facts in references/odoo/version-matrix.md were checked against the
official 17.0, 18.0, 19.0 and 20.0 branches. A project may run a patched fork,
a saas-* release or an old checkout, so before relying on a fact the skills
re-check it here. Read-only, standard library only.

Usage:
  python3 odoo_verify_facts.py --community ~/odoo/odoo-18.0 [--version 18] [--json]

Each fact reports expected (for that version), found (in the source) and
status: ok | differs | not-checkable (file missing).
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from odoo_common import dump, major_from_release_py  # noqa: E402

W = "addons/website"
FACTS = [
    # id, description, file(s), regex, expected by version {17,18,19,20}
    ("F01", "robots.txt template disallows everything when the request host is not the website domain",
     [f"{W}/views/website_templates.xml"], r"not website\._is_indexable_url\(url_root\)", {17: True, 18: True, 19: True, 20: True}),
    ("F02", "robots.txt template adds Disallow for /web/login, /web/signup, /web/reset_password and /my/",
     [f"{W}/views/website_templates.xml"], r"Disallow: /web/login", {17: False, 18: False, 19: False, 20: True}),
    ("F03", "/llms.txt route served from website.llms_txt",
     [f"{W}/controllers/main.py"], r"route\('/llms\.txt'", {17: False, 18: False, 19: False, 20: True}),
    ("F04", "sitemap cache lifetime is 12 hours",
     [f"{W}/controllers/main.py"], r"SITEMAP_CACHE_TIME\s*=\s*datetime\.timedelta\(hours=12\)", {17: True, 18: True, 19: True, 20: True}),
    ("F05", "45,000 URLs per sitemap file",
     [f"{W}/controllers/main.py"], r"LOC_PER_SITEMAP\s*=\s*45000", {17: True, 18: True, 19: True, 20: True}),
    ("F06", "paginated listing pages (pager page != 1) get meta noindex",
     [f"{W}/views/website_templates.xml"], r"pager\.get\('page', \{\}\)\.get\('num', 1\) != 1", {17: False, 18: False, 19: True, 20: True}),
    ("F07", "canonical/hreflang output only for public visitors (website.is_public_user())",
     [f"{W}/views/website_templates.xml"], r"rel=\"canonical\" t-att-href=\"website\._get_canonical_url\(canonical_params", {17: True, 18: False, 19: False, 20: False}),
    ("F08", "x-default hreflang emitted",
     [f"{W}/views/website_templates.xml", f"{W}/models/website.py"], r"x-default", {17: True, 18: True, 19: True, 20: True}),
    ("F09", "QWeb adds loading=\"lazy\" to every <img> without a loading attribute",
     [f"{W}/models/ir_qweb.py"], r"atts\['loading'\] = 'lazy'", {17: True, 18: True, 19: True, 20: True}),
    ("F10", "module-level slug() in http_routing (import slug)",
     ["addons/http_routing/models/ir_http.py"], r"^def slug\(", {17: True, 18: False, 19: False, 20: False}),
    ("F11", "request.website is set by the website module",
     [f"{W}/models/ir_http.py"], r"request\.website = ", {17: True, 18: True, 19: True, 20: False}),
    ("F12", "env.website property exists (Odoo 20)",
     ["odoo/orm/environments.py"], r"def website\(self\)", {17: False, 18: False, 19: False, 20: True}),
    ("F13", "route type='json' is a deprecated alias of 'jsonrpc'",
     ["odoo/http.py", "odoo/http/routing_map.py"], r"deprecated alias to @route\(type='jsonrpc'\)", {17: False, 18: False, 19: True, 20: True}),
    ("F14", "product pages use microdata (itemtype schema.org/Product) in website_sale templates",
     ["addons/website_sale/views/templates.xml", "addons/website_sale/templates/*.xml"], r"itemtype=\"http://schema\.org/Product\"", {17: True, 18: True, 19: False, 20: False}),
    ("F15", "product JSON-LD via _to_markup_data (Odoo 19)",
     ["addons/website_sale/models/product_template.py"], r"def _to_markup_data", {17: False, 18: False, 19: True, 20: False}),
    ("F16", "JSON-LD through website.structured_data.mixin (_prepare_jsonld_vals)",
     [f"{W}/models/mixins.py"], r"_name = 'website\.structured_data\.mixin'", {17: False, 18: False, 19: False, 20: True}),
    ("F17", "Offer availability (InStock/OutOfStock) in product JSON-LD",
     ["addons/website_sale/models/product_product.py"], r"schema\.org/(?:InStock|OutOfStock)", {17: False, 18: False, 19: False, 20: True}),
    ("F18", "product URL with a category path: canonical strips the category (19) ",
     ["addons/website_sale/models/website.py"], r"def _get_canonical_url", {17: False, 18: False, 19: True, 20: False}),
    ("F19", "product controller 301-redirects non-canonical product paths (category or /product prefix)",
     ["addons/website_sale/controllers/main.py"], r"if path != request\.httprequest\.path", {17: False, 18: False, 19: False, 20: True}),
    ("F20", "/website/info is listed in the sitemap when its views are active",
     [f"{W}/controllers/main.py"], r"route\('/website/info'.*sitemap=sitemap_website_info", {17: True, 18: True, 19: True, 20: False}),
    ("F21", "website_page.url is translatable (one URL per language)",
     [f"{W}/models/website_page.py"], r"url = fields\.Char\('Page URL', required=True, translate=True", {17: False, 18: False, 19: False, 20: True}),
    ("F22", "Redirects menu needs debug mode (groups base.group_no_one)",
     [f"{W}/views/website_rewrite.xml"], r"id=\"menu_website_rewrite\"[^>]*\n?[^>]*groups=\"base\.group_no_one\"|groups=\"base\.group_no_one\"[^>]*\n?[^>]*id=\"menu_website_rewrite\"",
     {17: True, 18: True, 19: True, 20: False}),
    ("F23", "default request.redirect code is 303",
     ["odoo/http.py", "odoo/http/requestlib.py"], r"def redirect\(self, location[^)]*code[^=]*=\s*303", {17: True, 18: True, 19: True, 20: True}),
    ("F24", "website_sale outputs an Organization JSON-LD on every page (19)",
     ["addons/website_sale/views/templates.xml", "addons/website_sale/templates/*.xml"], r"\"@type\": \"Organization\"", {17: False, 18: False, 19: True, 20: False}),
    ("F25", "layout outputs website._render_jsonld() (Organization fallback on every page)",
     [f"{W}/views/website_templates.xml"], r"website\._render_jsonld\(\)", {17: False, 18: False, 19: False, 20: True}),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--community", required=True)
    ap.add_argument("--version", type=int, choices=[17, 18, 19, 20])
    a = ap.parse_args()
    root = Path(os.path.expanduser(a.community)).resolve()
    rel = root / "odoo" / "release.py"
    detected = major_from_release_py(rel.read_text(errors="replace"))[0] if rel.is_file() else None
    v = a.version or detected
    out = {"community": str(root), "detected_major": detected, "checked_for": v, "facts": []}
    if v not in (17, 18, 19, 20):
        out["error"] = "unknown version: pass --version 17|18|19|20 or a Community path with odoo/release.py"
        dump(out)
        sys.exit(2)
    if detected and a.version and detected != a.version:
        out["warning"] = f"--version {a.version} but the source says {detected}; using {v}"
    for fid, desc, files, rx, exp in FACTS:
        texts = []
        for f in files:
            if "*" in f:
                for q in sorted(root.glob(f)):
                    texts.append(q.read_text(encoding="utf-8", errors="replace"))
                continue
            p = root / f
            if p.is_file():
                texts.append(p.read_text(encoding="utf-8", errors="replace"))
            elif p.with_suffix("").is_dir():
                for q in p.with_suffix("").rglob("*.py"):
                    texts.append(q.read_text(encoding="utf-8", errors="replace"))
        if not texts:
            # the file does not exist in this version: the feature cannot be there
            st = "ok" if exp[v] is False else "not-checkable"
            out["facts"].append({"id": fid, "fact": desc, "expected": exp[v], "found": None if st != "ok" else False,
                                 "status": st, "note": "file absent in this version"})
            continue
        found = any(re.search(rx, t, re.M | re.S if "\\n" in rx else re.M) for t in texts)
        out["facts"].append({"id": fid, "fact": desc, "expected": exp[v], "found": found,
                             "status": "ok" if found == exp[v] else "differs"})
    out["summary"] = {s: sum(1 for f in out["facts"] if f["status"] == s) for s in ("ok", "differs", "not-checkable")}
    dump(out)


if __name__ == "__main__":
    main()
