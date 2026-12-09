#!/usr/bin/env python3
"""Scan Odoo custom (and optionally Enterprise) addons for SEO and version-compatibility problems.

Read-only. Standard library only (Python 3.9+). Never edits files.

Usage:
  python3 odoo_code_scan.py --version 18 --addons ~/acme/custom_addons [--addons ...]
      [--enterprise ~/odoo/enterprise-18.0] [--rules OC01,OC04] [--json]

Every finding has file:line, a rule id (OCxx, documented in
references/odoo/code-rules.md), a severity and the Odoo versions it applies to.
Rules were derived from the Odoo 17.0/18.0/19.0/20.0 source; a rule that does
not apply to --version is skipped.
"""
from __future__ import annotations

import argparse
import ast
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from odoo_common import dump, finding  # noqa: E402

RULES = {
    "OC01": ("request.website used", (20,)),
    "OC02": ("module-level slug/unslug/url_for/slugify import from http_routing", (18, 19, 20)),
    "OC03": ("type='json' route (deprecated alias of 'jsonrpc')", (19, 20)),
    "OC04": ("public website GET route without a sitemap= value", (17, 18, 19, 20)),
    "OC05": ("sitemap=True on a route that redirects", (17, 18, 19, 20)),
    "OC06": ("redirect without an explicit code (303 by default)", (17, 18, 19, 20)),
    "OC07": ("public HTML route rendering a template without website=True", (17, 18, 19, 20)),
    "OC08": ("_get_canonical_url call/override incompatible with this version", (18, 19, 20)),
    "OC09": ("_get_alternate_languages (removed after 17)", (18, 19, 20)),
    "OC10": ("template rendered by a public route does not call website.layout", (17, 18, 19, 20)),
    "OC11": ("template adds canonical/robots/description/hreflang to <head>", (17, 18, 19, 20)),
    "OC12": ("hard-coded JSON-LD that duplicates Odoo's own markup", (17, 18, 19, 20)),
    "OC13": ("xpath anchored on itemprop/itemscope (microdata removed from website_sale in 19)", (17, 18, 19, 20)),
    "OC14": ("JSON-LD hook for another version (_to_markup_data / _prepare_jsonld_vals)", (17, 18, 19, 20)),
    "OC15": ("sitemap_qs2dom result used as a list (it returns a Domain in 19+)", (19, 20)),
    "OC16": ("website.rewrite data record with a temporary (302) redirect", (17, 18, 19, 20)),
    "OC17": ("data file sets website_indexed False / unpublishes pages", (17, 18, 19, 20)),
    "OC18": ("<img> without alt or without width/height in a template", (17, 18, 19, 20)),
    "OC19": ("hard-coded localhost / :8069 / http:// URL in templates or data", (17, 18, 19, 20)),
    "OC20": ("web.base.url set in a data file", (17, 18, 19, 20)),
    "OC21": ("record page route on a model without website.seo.metadata", (17, 18, 19, 20)),
    "OC22": ("product URL built by hand (/shop/product/... redirects)", (17, 18, 19, 20)),
    "OC23": ("override of /robots.txt, /sitemap.xml or /llms.txt", (17, 18, 19, 20)),
    "OC24": ("get_request_website imported (removed in 20)", (20,)),
}

ROUTE_NAMES = {"route"}
SEV_ORDER = ["Critical", "High", "Medium", "Low", "Info"]


def rel(path, base):
    try:
        return str(Path(path).relative_to(base))
    except ValueError:
        return str(path)


def kw(call, name, default=None):
    for k in call.keywords:
        if k.arg == name:
            try:
                return ast.literal_eval(k.value)
            except Exception:
                return "<expr>"
    return default


def has_kw(call, name):
    return any(k.arg == name for k in call.keywords)


def route_paths(call):
    if call.args:
        try:
            v = ast.literal_eval(call.args[0])
        except Exception:
            return ["<expr>"]
        return v if isinstance(v, list) else [v]
    v = kw(call, "route")
    return v if isinstance(v, list) else ([v] if v else [])


def is_route_decorator(dec):
    if not isinstance(dec, ast.Call):
        return False
    f = dec.func
    return (isinstance(f, ast.Attribute) and f.attr in ROUTE_NAMES) or (isinstance(f, ast.Name) and f.id in ROUTE_NAMES)


class PyScanner(ast.NodeVisitor):
    def __init__(self, ctx, path, src):
        self.ctx, self.path, self.src = ctx, path, src
        self.v = ctx.version
        self.class_stack = []

    def report(self, rule, sev, line, msg, fix=None, evidence=None):
        self.ctx.add(rule, sev, self.path, line, msg, fix, evidence)

    # imports ------------------------------------------------------------
    def visit_ImportFrom(self, node):
        mod = node.module or ""
        names = [a.name for a in node.names]
        if mod.endswith("http_routing.models.ir_http"):
            bad = [n for n in names if n in ("slug", "unslug", "unslug_url", "url_for", "url_lang", "slugify", "slugify_one", "is_multilang_url")]
            if bad and self.v >= 18:
                self.report("OC02", "High", node.lineno,
                            f"Imports {', '.join(bad)} from http_routing: these module-level helpers were removed in Odoo 18 (ImportError at module load).",
                            fix="Use self.env['ir.http']._slug(record), ._unslug(), ._url_for(), ._slugify() (QWeb keeps slug() and url_for()).")
        if mod.endswith("website.models.ir_http") and "get_request_website" in names and self.v >= 20:
            self.report("OC24", "High", node.lineno, "get_request_website was removed in Odoo 20.",
                        fix="Use self.env.website (empty recordset outside a website request).")
        self.generic_visit(node)

    # attribute use ------------------------------------------------------
    def visit_Attribute(self, node):
        if (self.v >= 20 and node.attr == "website" and isinstance(node.value, ast.Name)
                and node.value.id == "request"):
            self.report("OC01", "High", node.lineno,
                        "request.website does not exist in Odoo 20 (AttributeError at runtime). The current website is self.env.website / request.env.website.",
                        fix="Replace request.website with self.env.website (models/controllers) or request.env.website.")
        if node.attr == "get_request_website" and self.v >= 20:
            self.report("OC24", "High", node.lineno, "ir_http.get_request_website() was removed in Odoo 20.", fix="Use self.env.website.")
        self.generic_visit(node)

    def visit_Call(self, node):
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else None)
        if name == "_get_canonical_url":
            if self.v == 18:
                self.report("OC08", "High", node.lineno,
                            "website._get_canonical_url() does not exist in Odoo 18 (17 had it with canonical_params; 19+ have it without arguments).",
                            fix="In 18 build it with self.env['ir.http']._url_localized(lang_code=request.lang.code, canonical_domain=website.get_base_url()).")
            elif self.v >= 19 and (node.args or node.keywords):
                self.report("OC08", "High", node.lineno, "_get_canonical_url() takes no arguments in Odoo 19+ (canonical_params was removed after 17).")
        if name == "_get_alternate_languages" and self.v >= 18:
            self.report("OC09", "High", node.lineno, "website._get_alternate_languages() was removed after Odoo 17; hreflang is built in website.layout from frontend_languages and url_localized().")
        if name == "sitemap_qs2dom" and self.v >= 19:
            parent = getattr(node, "_parent", None)
            if isinstance(parent, ast.BinOp) and isinstance(parent.op, ast.Add):
                self.report("OC15", "Medium", node.lineno,
                            "sitemap_qs2dom() returns a Domain object in Odoo 19+; adding it to a list with + fails.",
                            fix="Combine with Domain: dom = sitemap_qs2dom(...) & Domain(...)")
        self.generic_visit(node)

    def visit_AugAssign(self, node):
        if self.v >= 19 and isinstance(node.op, ast.Add) and isinstance(node.value, ast.Call):
            f = node.value.func
            n = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else None)
            if n == "sitemap_qs2dom":
                self.report("OC15", "Medium", node.lineno, "dom += sitemap_qs2dom(...): it returns a Domain in Odoo 19+, not a list.",
                            fix="Use dom &= sitemap_qs2dom(...) with dom = Domain(...).")
        self.generic_visit(node)

    def visit_ClassDef(self, node):
        info = {"name": node.name, "_name": None, "_inherit": []}
        for st in node.body:
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                t = st.targets[0].id
                try:
                    val = ast.literal_eval(st.value)
                except Exception:
                    continue
                if t == "_name":
                    info["_name"] = val
                elif t == "_inherit":
                    info["_inherit"] = val if isinstance(val, list) else [val]
        self.ctx.models.append((self.path, node.lineno, info))
        self.class_stack.append(info)
        self.generic_visit(node)
        self.class_stack.pop()

    def visit_FunctionDef(self, node):
        cls = self.class_stack[-1] if self.class_stack else {}
        model = cls.get("_name") or (cls.get("_inherit") or [None])[0]
        if node.name == "_to_markup_data" and self.v != 19:
            self.report("OC14", "High" if self.v >= 20 else "Info", node.lineno,
                        f"_to_markup_data() is the Odoo 19 JSON-LD hook; Odoo {self.v} never calls it, so this markup change has no effect."
                        + (" Odoo 20 uses _prepare_jsonld_vals() / _get_jsonld_dict() (website.structured_data.mixin)." if self.v >= 20 else " Odoo 17/18 product markup is microdata in QWeb templates."),
                        evidence={"model": model})
        if node.name in ("_prepare_jsonld_vals", "_get_jsonld_dict", "_render_jsonld") and self.v < 20:
            self.report("OC14", "Info", node.lineno, f"{node.name}() is an Odoo 20 hook; Odoo {self.v} never calls it.", evidence={"model": model})
        if node.name == "_get_canonical_url" and self.v >= 19 and len(node.args.args) > 1:
            self.report("OC08", "High", node.lineno, "Override of _get_canonical_url with extra parameters: Odoo 19+ calls it without arguments.")
        if node.name == "_get_alternate_languages" and self.v >= 18:
            self.report("OC09", "Medium", node.lineno, "Override of _get_alternate_languages: Odoo 18+ never calls it.")
        for dec in node.decorator_list:
            if is_route_decorator(dec):
                self.check_route(node, dec, model)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def check_route(self, fn, dec, model):
        paths = route_paths(dec)
        rtype = kw(dec, "type", "http")
        auth = kw(dec, "auth", "user")
        website = kw(dec, "website", False)
        methods = kw(dec, "methods", None)
        get_ok = methods in (None, "<expr>") or (isinstance(methods, (list, tuple)) and "GET" in methods)
        body_src = ast.get_source_segment(self.src, fn) or ""
        renders = re.findall(r"request\.render\(\s*['\"]([\w.]+)['\"]", body_src)
        redirects = []
        for n in ast.walk(fn):
            if isinstance(n, ast.Call):
                f = n.func
                nm = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
                if nm in ("redirect", "redirect_query"):
                    code = None
                    for k in n.keywords:
                        if k.arg == "code":
                            try:
                                code = ast.literal_eval(k.value)
                            except Exception:
                                code = "<expr>"
                    pos_code_idx = 1 if nm == "redirect" else 2
                    if code is None and len(n.args) > pos_code_idx:
                        try:
                            code = ast.literal_eval(n.args[pos_code_idx])
                        except Exception:
                            code = "<expr>"
                    redirects.append((n.lineno, code))
        self.ctx.routes.append({"file": self.path, "line": fn.lineno, "function": fn.name, "paths": paths, "type": rtype,
                                "auth": auth, "website": website, "sitemap": kw(dec, "sitemap", "<absent>") if has_kw(dec, "sitemap") else "<absent>",
                                "methods": methods, "renders": renders, "model": model})
        if rtype == "json" and self.v >= 19:
            self.report("OC03", "Low", fn.lineno, "@route(type='json') is a deprecated alias since Odoo 19.", fix="Use type='jsonrpc'.",
                        evidence={"paths": paths})
        public_html = rtype == "http" and auth in ("public", "none") and get_ok
        if public_html and website is True and not has_kw(dec, "sitemap"):
            self.report("OC04", "Medium", fn.lineno,
                        "Public website GET route with no sitemap= value: Odoo logs 'No Sitemap value provided' and, when the route has no required arguments, lists it in /sitemap.xml automatically.",
                        fix="Add sitemap=False for utility pages, or sitemap=<function> that yields only canonical, indexable URLs.",
                        evidence={"paths": paths})
        if public_html and kw(dec, "sitemap") is True and redirects:
            self.report("OC05", "Medium", fn.lineno,
                        "sitemap=True on a route that can redirect: the sitemap may list URLs that redirect (Odoo 20 logs a warning for this).",
                        fix="Use a sitemap function that yields only the final URLs.", evidence={"paths": paths})
        if public_html:
            for line, code in redirects:
                if code is None:
                    self.report("OC06", "Low", line,
                                "request.redirect() without code= sends 303 (temporary). If this URL moved for good, search engines should get 301/308.",
                                fix="request.redirect(url, code=301) for permanent moves; keep 303 for actions/forms.", evidence={"paths": paths})
                elif code in (302, 303, 307):
                    self.report("OC06", "Info", line, f"Redirect with code {code} (temporary) in a public page route.", evidence={"paths": paths})
        if public_html and website is not True and renders:
            self.report("OC07", "Medium", fn.lineno,
                        "Public HTML route renders a template without website=True: no website context (wrong language and domain, no SEO head from website.layout, no 404 page).",
                        fix="Add website=True (and sitemap=...) to the route.", evidence={"paths": paths, "templates": renders})
        non_html = bool(re.search(r"mimetype\s*=|Content-Type", body_src))
        if public_html and website is True and not non_html:
            for tmpl in renders:
                self.ctx.rendered_templates.append((tmpl, self.path, fn.lineno, paths))
            for p in paths:
                if isinstance(p, str) and p in ("/robots.txt", "/sitemap.xml", "/llms.txt"):
                    self.report("OC23", "Medium", fn.lineno, f"Overrides {p}: compare the output with Odoo's standard behaviour for this version (domain check, Sitemap line, 12 h cache).",
                                evidence={"paths": paths})
                if isinstance(p, str):
                    for m in re.finditer(r"<model\(['\"]([\w.]+)['\"]\):\w+>", p):
                        self.ctx.record_routes.append((m.group(1), self.path, fn.lineno, p))


class Ctx:
    def __init__(self, version):
        self.version = version
        self.findings = []
        self.routes = []
        self.models = []
        self.rendered_templates = []
        self.record_routes = []
        self.templates = {}   # xml id -> {"file", "line", "calls_layout", "inherit"}
        self.base = None
        self.origin = "custom"

    def add(self, rule, sev, path, line, msg, fix=None, evidence=None):
        if self.version not in RULES[rule][1]:
            return
        if self.origin == "enterprise" and sev in ("Critical", "High", "Medium"):
            sev = "Info"  # cannot be edited by the user; still useful context
        f = finding(rule, sev, msg, evidence, fix=fix)
        f["file"] = rel(path, self.base) if self.base else str(path)
        f["line"] = line
        f["origin"] = self.origin
        self.findings.append(f)


# ------------------------------------------------------------------ XML
TEMPLATE_RE = re.compile(r"<(template|record)\b[^>]*?\bid=['\"]([\w.]+)['\"][^>]*>", re.S)


def line_of(text, idx):
    return text.count("\n", 0, idx) + 1


def t_set_blocks(body, name):
    """(start, end) of the content of each non-empty <t t-set="name"> in body, nested <t> included."""
    out = []
    for o in re.finditer(r"<t\b[^>]*\bt-set=['\"]%s['\"][^>]*>" % re.escape(name), body):
        if o.group(0).endswith("/>"):
            continue
        depth, pos = 1, o.end()
        for tag in re.finditer(r"<t\b[^>]*?(/?)>|</t\s*>", body[pos:]):
            if tag.group(0).startswith("</"):
                depth -= 1
            elif not tag.group(1):
                depth += 1
            if depth == 0:
                out.append((pos, pos + tag.start()))
                break
    return out


def scan_xml(ctx, path, module):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    # template blocks (rough but line-accurate)
    for m in re.finditer(r"<template\b([^>]*)>(.*?)</template>", text, re.S):
        attrs, body = m.group(1), m.group(2)
        tid = re.search(r"\bid=['\"]([\w.]+)['\"]", attrs)
        inh = re.search(r"\binherit_id=['\"]([\w.]+)['\"]", attrs)
        tid = tid.group(1) if tid else None
        full = tid if (not tid or "." in tid) else f"{module}.{tid}"
        line = line_of(text, m.start())
        calls_layout = bool(re.search(r"t-call=['\"](website\.layout|web\.frontend_layout|portal\.portal_layout|portal\.frontend_layout)['\"]", body))
        tcalls = re.findall(r"t-call=['\"]([\w.]+)['\"]", body)
        if full:
            ctx.templates[full] = {"file": str(path), "line": line, "calls_layout": calls_layout,
                                   "inherit": inh.group(1) if inh else None,
                                   "tcalls": [c if "." in c else f"{module}.{c}" for c in tcalls]}
        inherit = inh.group(1) if inh else ""
        defines_layout = full in ("website.layout", "web.layout", "web.frontend_layout")
        head_xpaths = (not defines_layout) and (re.findall(r"<xpath[^>]*expr=['\"][^'\"]*head[^'\"]*['\"]", body)
                                                or inherit in ("website.layout", "web.layout", "web.frontend_layout"))
        for pat, what, sev in ((r"rel=['\"]canonical['\"]", "rel=canonical", "High"),
                               (r"name=['\"]robots['\"]", "meta robots", "Medium"),
                               (r"name=['\"]description['\"]", "meta description", "Medium"),
                               (r"hreflang=", "hreflang", "High")):
            for mm in re.finditer(pat, body):
                if head_xpaths:
                    ctx.add("OC11", sev, path, line_of(text, m.start(2) + mm.start()),
                            f"Template {full} adds {what} to the page head. website.layout already outputs it, so pages get two (search engines may ignore both).",
                            fix="Pass values to website.layout instead (seo_object/main_object for meta, website_indexed for robots) or replace Odoo's tag with an xpath position='replace'.",
                            evidence={"template": full, "inherit_id": inherit or None})
        if not head_xpaths:
            # <t t-set="head"> content is printed inside <head> by web.layout. Meta robots is left out
            # here: website.layout prints it only on noindex pages, and Odoo sets it this way itself.
            for hs, he in t_set_blocks(body, "head"):
                for pat, what, sev in ((r"rel=['\"]canonical['\"]", "rel=canonical", "High"),
                                       (r"name=['\"]description['\"]", "meta description", "Medium"),
                                       (r"hreflang=", "hreflang", "High")):
                    for mm in re.finditer(pat, body[hs:he]):
                        ctx.add("OC11", sev, path, line_of(text, m.start(2) + hs + mm.start()),
                                f"Template {full} adds {what} to the page head through <t t-set=\"head\">. website.layout already outputs it, so pages get two (search engines may ignore both).",
                                fix="Pass values to website.layout instead (seo_object/main_object for meta) or replace Odoo's tag with an xpath position='replace'.",
                                evidence={"template": full, "inherit_id": inherit or None, "via": "t-set head"})
        for mm in re.finditer(r"application/ld\+json", body):
            v = ctx.version
            seg = body[mm.start(): mm.start() + 1500]
            types = re.findall(r"['\"]@type['\"]\s*:\s*['\"](\w+)['\"]", seg)
            dup = set()
            if v >= 19:
                dup |= {"Product", "ProductGroup", "Offer"} & set(types)
            if v >= 20:
                dup |= {"Organization", "BreadcrumbList", "BlogPosting", "Event", "JobPosting", "Course", "QAPage"} & set(types)
            if v == 19 and "Organization" in types:
                dup.add("Organization (website_sale adds one on every page in 19)")
            if module in ("website", "website_sale"):
                dup = set()  # these modules are the source of Odoo's own markup
            sev = "High" if dup else "Info"
            ctx.add("OC12", sev, path, line_of(text, m.start(2) + mm.start()),
                    (f"Hard-coded JSON-LD ({', '.join(types) or 'types not literal'}) duplicates Odoo {v}'s built-in markup: {', '.join(sorted(dup))}."
                     if dup else f"Hard-coded JSON-LD ({', '.join(types) or 'types not literal'}): check it does not duplicate markup from other modules and uses only facts shown on the page."),
                    fix=("Odoo 20: extend _prepare_jsonld_vals()/_get_jsonld_dict() instead. Odoo 19: extend _to_markup_data()." if dup else None),
                    evidence={"template": full})
        for mm in re.finditer(r"<xpath[^>]*expr=['\"]([^'\"]*@item(?:prop|scope|type)[^'\"]*)['\"]", body):
            if not inherit.startswith("website_sale."):
                continue  # base.contact & others still use microdata in 19/20
            sev = "High" if ctx.version >= 19 else "Low"
            ctx.add("OC13", sev, path, line_of(text, m.start(2) + mm.start()),
                    ("xpath anchored on microdata attributes: website_sale removed product microdata in Odoo 19, so this view fails to apply (view validation error on install/upgrade)."
                     if ctx.version >= 19 else "xpath anchored on microdata attributes: works on 17/18 but breaks on upgrade to 19+ (microdata removed)."),
                    fix="Anchor on stable ids/classes or t-field expressions instead.", evidence={"expr": mm.group(1), "template": full})
        for mm in re.finditer(r"<img\b([^>]*)>", body):
            a = mm.group(1)
            ln = line_of(text, m.start(2) + mm.start())
            if not re.search(r"\b(alt|t-att-alt|t-attf-alt)=", a):
                ctx.add("OC18", "Low", path, ln, "<img> without alt in a frontend template.", evidence={"template": full, "tag": ("<img" + a)[:160]})
            if not (re.search(r"\b(width|t-att-width)=", a) and re.search(r"\b(height|t-att-height)=", a)) and "t-att-src" not in a and "t-attf-src" not in a and "src=" in a:
                ctx.add("OC18", "Info", path, ln, "<img> without width/height (layout shift risk).", evidence={"template": full})
        for mm in re.finditer(r"/shop/product/", body):
            ctx.add("OC22", "Low", path, line_of(text, m.start(2) + mm.start()),
                    "Product URL built by hand with /shop/product/: Odoo answers it with a 301 to /shop/<slug>, so every link costs a redirect hop.",
                    fix="Use product.website_url (or product._get_product_url() in 19+).", evidence={"template": full})
    # data records
    for m in re.finditer(r"<record\b([^>]*)>(.*?)</record>", text, re.S):
        attrs, body = m.group(1), m.group(2)
        model = re.search(r"\bmodel=['\"]([\w.]+)['\"]", attrs)
        model = model.group(1) if model else ""
        line = line_of(text, m.start())
        if model == "website.rewrite":
            rt = re.search(r"name=['\"]redirect_type['\"][^>]*>\s*(\w+)\s*<", body) or re.search(r"name=['\"]redirect_type['\"]\s+eval=['\"]'?(\w+)", body)
            if rt and rt.group(1) == "302":
                ctx.add("OC16", "Medium", path, line, "website.rewrite record uses 302 (temporary). Use 301 (or 308) for permanent moves so the target gets the ranking signals.")
        if model in ("website.page", "ir.ui.view") and re.search(r"name=['\"]website_indexed['\"][^>]*(eval=['\"]False['\"]|>\s*False\s*<|>\s*0\s*<)", body):
            ctx.add("OC17", "Info", path, line, f"Data file sets website_indexed=False on a {model} record (page gets meta noindex and leaves the sitemap). Check it is intended.")
        if model == "ir.config_parameter" and re.search(r"web\.base\.url\b", body):
            ctx.add("OC20", "High", path, line, "Data file sets web.base.url. Odoo uses it for canonical and hreflang URLs when the website has no Domain, so a wrong value (staging, localhost) leaks into production pages.",
                    fix="Set the website Domain instead and leave web.base.url to the server (or set web.base.url.freeze in production only).")
    for mm in re.finditer(r"(https?://(?:localhost|127\.0\.0\.1)[^\s'\"<]*|[\w.-]+:8069\b)", text):
        ctx.add("OC19", "Low", path, line_of(text, mm.start()), "Hard-coded local URL in a frontend/data file.", evidence=mm.group(0)[:120])


def scan_tree(ctx, root, origin):
    ctx.origin = origin
    ctx.base = root
    for mod_dir in sorted([p for p in root.iterdir() if p.is_dir()] if not (root / "__manifest__.py").is_file() else [root]):
        if not (mod_dir / "__manifest__.py").is_file():
            continue
        module = mod_dir.name
        for py in sorted(mod_dir.rglob("*.py")):
            if "/tests/" in str(py) or "/migrations/" in str(py) or "/upgrades/" in str(py):
                continue
            try:
                src = py.read_text(encoding="utf-8", errors="replace")
                tree = ast.parse(src)
            except (SyntaxError, OSError) as e:
                ctx.findings.append({"id": "PARSE", "severity": "Info", "message": f"Could not parse: {e}", "file": rel(py, root), "line": 0, "origin": origin})
                continue
            for parent in ast.walk(tree):
                for child in ast.iter_child_nodes(parent):
                    child._parent = parent
            PyScanner(ctx, py, src).visit(tree)
        for xml in sorted(mod_dir.rglob("*.xml")):
            if "/i18n/" in str(xml) or "/tests/" in str(xml) or "/static/" in str(xml) and "/static/src/xml" not in str(xml):
                continue
            scan_xml(ctx, xml, module)


def post_checks(ctx):
    # OC10: templates rendered by public routes without website.layout
    def reaches_layout(name, seen=None):
        seen = seen or set()
        if name in seen:
            return None
        seen.add(name)
        t = ctx.templates.get(name)
        if t is None:
            return None  # defined outside the scanned paths: unknown
        if t["calls_layout"]:
            return True
        unknown = False
        for c in t.get("tcalls", []):
            r = reaches_layout(c, seen)
            if r:
                return True
            if r is None:
                unknown = True
        return None if unknown else False

    done = set()
    for tmpl, path, line, paths in ctx.rendered_templates:
        t = ctx.templates.get(tmpl)
        if any(isinstance(p, str) and re.search(r"\.(txt|xml|json|ics|csv|rss|atom)$", p) for p in paths):
            continue
        if (tmpl, line) in done:
            continue
        done.add((tmpl, line))
        if t and not t.get("inherit") and reaches_layout(tmpl) is False:
            ctx.origin = "custom"
            ctx.add("OC10", "Medium", Path(path), line,
                    f"Route renders {tmpl}, which does not t-call website.layout: no canonical, meta description, hreflang, Open Graph or analytics in the head.",
                    fix="Wrap the template body in <t t-call=\"website.layout\">.", evidence={"template_file": t["file"], "paths": paths})
    # OC21: record routes whose custom model lacks website.seo.metadata
    defined = {}
    for path, line, info in ctx.models:
        if info.get("_name"):
            defined.setdefault(info["_name"], []).append((path, line, info))
    inherits_by_model = {}
    for path, line, info in ctx.models:
        target = info.get("_name") or (info.get("_inherit") or [None])[0]
        if target:
            inherits_by_model.setdefault(target, set()).update(info.get("_inherit") or [])
    seen_rr = set()
    for model, path, line, p in ctx.record_routes:
        if (model, str(path), line) in seen_rr:
            continue
        seen_rr.add((model, str(path), line))
        if model in defined and "website.seo.metadata" not in inherits_by_model.get(model, set()):
            ctx.origin = "custom"
            ctx.add("OC21", "Medium", Path(path), line,
                    f"Public record page for {model} but the model does not inherit website.seo.metadata: editors cannot set a meta title, description or social image per record.",
                    fix=f"_inherit = [..., 'website.seo.metadata'] on {model} and pass main_object=record to the template.", evidence={"route": p})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", type=int, required=True, choices=[17, 18, 19, 20])
    ap.add_argument("--addons", action="append", default=[], help="custom addons path (repeatable)")
    ap.add_argument("--enterprise", help="Enterprise addons path (scanned as context; severities capped at Info)")
    ap.add_argument("--rules", help="comma list of rule ids to keep (default all)")
    ap.add_argument("--json", action="store_true", default=True)
    a = ap.parse_args()
    if not a.addons and not a.enterprise:
        ap.error("give at least one --addons path")
    ctx = Ctx(a.version)
    scanned = []
    for p in a.addons:
        root = Path(os.path.expanduser(p)).resolve()
        if not root.is_dir():
            print(f"error: not a directory: {root}", file=sys.stderr)
            sys.exit(2)
        scan_tree(ctx, root, "custom")
        scanned.append(str(root))
    if a.enterprise:
        root = Path(os.path.expanduser(a.enterprise)).resolve()
        if root.is_dir():
            scan_tree(ctx, root, "enterprise")
            scanned.append(str(root))
    post_checks(ctx)
    keep = set(r.strip() for r in a.rules.split(",")) if a.rules else None
    fs = [f for f in ctx.findings if keep is None or f["id"] in keep]
    fs.sort(key=lambda f: (SEV_ORDER.index(f["severity"]), f["id"], f.get("file", ""), f.get("line", 0)))
    out = {
        "version": a.version, "scanned": scanned,
        "rules_applied": {k: v[0] for k, v in RULES.items() if a.version in v[1]},
        "summary": {s: sum(1 for f in fs if f["severity"] == s) for s in SEV_ORDER},
        "by_rule": {r: sum(1 for f in fs if f["id"] == r) for r in sorted({f["id"] for f in fs})},
        "routes": [r for r in ctx.routes if r["type"] == "http" and r["auth"] in ("public", "none")][:300],
        "findings": fs,
    }
    dump(out)


if __name__ == "__main__":
    main()
