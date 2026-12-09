#!/usr/bin/env python3
"""Odoo-specific live checks for a public Odoo 17/18/19/20 website.

Report-only: GET/HEAD requests, plus one read-only JSON-RPC call to
/web/webclient/version_info for version detection (disable with --no-rpc).
Standard library only (Python 3.9+).

Usage:
  python3 odoo_live_probe.py https://www.example.com [--version 18]
      [--site-role production|staging|unknown] [--checks all|robots,sitemap,...]
      [--pages /contactus --pages /shop/my-product-12] [--sample 10] [--insecure]

Checks: detect, robots, sitemap, head, products, lazy, exposure, llms, errors, urls
Output: JSON on stdout with facts and findings (stable ids, severities).
Expected behaviour per version comes from references/odoo/version-matrix.md,
which was verified against the Odoo 17.0/18.0/19.0/20.0 source.
"""
from __future__ import annotations

import argparse
import random
import re
import string
import sys
import urllib.parse
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from odoo_common import (SUPPORTED_MAJORS, dump, fetch, find_nodes, finding, follow,  # noqa: E402
                         jsonld_types, jsonrpc, parse_page)

ALL_CHECKS = ["detect", "robots", "sitemap", "head", "products", "lazy", "exposure", "llms", "errors", "urls"]
SM_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
PRODUCT_RE = re.compile(r"^/(?:[a-z]{2,3}(?:_[a-zA-Z0-9]{2,4})?/)?shop/(?!category/|page/|cart|checkout|confirm|payment|address|wishlist|compare|pricelist|product/)([^/?#]+-\d+)/?$")
CATEGORY_RE = re.compile(r"/shop/category/([^/?#]+-\d+)")
BLOGPOST_RE = re.compile(r"/blog/[^/]+-\d+/[^/?#]+-\d+")


class Probe:
    def __init__(self, base, version=None, role="unknown", timeout=20, sample=10, insecure=False, rpc=True):
        if not re.match(r"^https?://", base):
            base = "https://" + base
        p = urllib.parse.urlsplit(base)
        self.base = f"{p.scheme}://{p.netloc}"
        self.host = hostkey(p)
        self.version = version
        self.role = role
        self.kw = {"timeout": timeout, "insecure": insecure}
        self.sample = sample
        self.rpc = rpc
        self.out = {"meta": {"base": self.base, "site_role": role, "version_given": version},
                    "checks": {}, "findings": []}
        self.sitemap_urls = []
        self.home_html = None
        self.langs = []

    # helpers ---------------------------------------------------------------
    def u(self, path):
        return urllib.parse.urljoin(self.base + "/", path.lstrip("/"))

    def add(self, check, f):
        f["check"] = check
        self.out["findings"].append(f)

    def facts(self, check, **kv):
        self.out["checks"].setdefault(check, {}).update(kv)

    def v(self):
        return self.version or 0

    # checks ----------------------------------------------------------------
    def check_detect(self):
        r, hops = follow(self.u("/"), **self.kw)
        self.facts("detect", home_status=r.status, home_hops=hops, error=r.error)
        if r.error or r.status is None:
            self.add("detect", finding("home-unreachable", "Critical", "Homepage could not be fetched.", r.error))
            return
        html = r.text
        self.home_html = html
        page = parse_page(html)
        gen = page.meta(name="generator")
        sv = re.search(r'"server_version_info"\s*:\s*\[\s*(?:"saas~)?(\d+)', html)
        detected = int(sv.group(1)) if sv else None
        rpc_version = None
        if self.rpc:
            rr, js = jsonrpc(self.u("/web/webclient/version_info"), timeout=self.kw["timeout"],
                             insecure=self.kw["insecure"])
            if js and isinstance(js.get("result"), dict):
                info = js["result"].get("server_version_info") or []
                if info:
                    try:
                        rpc_version = int(str(info[0]).replace("saas~", "").split(".")[0])
                    except ValueError:
                        rpc_version = None
                self.facts("detect", rpc_server_version=js["result"].get("server_version"))
        self.facts("detect", generator=gen, html_server_version_major=detected, rpc_version_major=rpc_version,
                   html_lang=page.html_lang)
        is_odoo = bool(gen and any("odoo" in g.lower() for g in gen)) or detected or rpc_version
        if not is_odoo:
            self.add("detect", finding("not-odoo", "High", "No Odoo signature found (generator meta, session info, version RPC). Odoo-specific checks may not apply.", {"generator": gen}))
        live = rpc_version or detected
        if self.version and live and live != self.version:
            self.add("detect", finding("version-mismatch", "High",
                     f"Live site reports Odoo {live} but the audit was set to {self.version}. Use the live version or check you audit the right site.",
                     {"given": self.version, "live": live}))
        if not self.version and live:
            self.version = live
        self.out["meta"]["version_used"] = self.version
        if self.version and self.version not in SUPPORTED_MAJORS:
            self.add("detect", finding("version-unsupported", "Info", f"Odoo {self.version} is outside the verified 17-20 range."))
        # languages from hreflang on the homepage
        self.langs = [h for h in page.hreflangs() if h.get("hreflang") and h["hreflang"] != "x-default"]
        if rpc_version or detected:
            self.add("detect", finding("version-disclosed", "Info",
                     "The public site discloses the exact Odoo version (session info in HTML and/or /web/webclient/version_info). Standard Odoo behaviour; keep the server patched.",
                     {"major": live}))

    def check_robots(self):
        r = fetch(self.u("/robots.txt"), **self.kw)
        txt = r.text if r.status == 200 else ""
        self.facts("robots", status=r.status, bytes=len(r.body), content=txt[:4000])
        if r.status != 200:
            sev = "High" if (r.status or 500) >= 500 else "Medium"
            self.add("robots", finding("robots-not-200", sev, f"/robots.txt returned {r.status}. Odoo always serves it from the website module, so a non-200 usually means a proxy rule or a broken override.", r.as_dict()))
            return
        groups = parse_robots(txt)
        self.facts("robots", groups=groups)
        star = [g for g in groups if "*" in g["agents"]]
        disallow_all = any("/" in g["disallow"] for g in star)
        sitemaps = re.findall(r"(?im)^\s*sitemap:\s*(\S+)", txt)
        self.facts("robots", sitemaps=sitemaps, odoo_template="#   custom   #" in txt)
        if disallow_all:
            other = [s for s in sitemaps if hostkey(urllib.parse.urlsplit(s if "//" in s else "https://" + s)) not in (self.host, None)]
            msg = ("robots.txt has 'Disallow: /' for all crawlers. In Odoo this is what the standard template outputs when the "
                   "Website 'Domain' setting does not match the host the request came in on (website._is_indexable_url). "
                   "It also explains a 'noindex' meta on every page.")
            sev = {"production": "Critical", "staging": "Info"}.get(self.role, "High")
            self.add("robots", finding("robots-disallow-all", sev, msg, {"sitemap_lines": sitemaps, "other_host_sitemaps": other},
                     fix="Website > Configuration > Settings > Domain must equal the public host (with or without www, http/https ignored). "
                         "If the domain is right, look for a custom robots.txt override or proxy rule.", ref="version-matrix.md#robots"))
        if not sitemaps:
            self.add("robots", finding("robots-no-sitemap", "Medium", "No Sitemap: line. The standard Odoo template always adds one, so the template or the whole route was overridden."))
        for s in sitemaps:
            h = hostkey(urllib.parse.urlsplit(s))
            if h and h != self.host:
                self.add("robots", finding("robots-sitemap-other-host", "High", f"Sitemap line points to another host ({h}). Odoo writes website.domain here when the request host is not the indexable domain.", s))
        # Odoo 20 adds login/portal disallows; 17-19 do not
        login_dis = any(p.startswith("/web/login") for g in star for p in g["disallow"])
        if self.v() and self.v() < 20 and not login_dis:
            self.add("robots", finding("robots-no-login-disallow", "Low",
                     "robots.txt does not disallow /web/login, /web/signup, /web/reset_password or /my/. Odoo 20 adds these by default; on 17-19 add them in Website > Configuration > Settings > Edit robots.txt if you want crawlers to skip them (they already serve noindex? check the 'exposure' check).",
                     versions="17-19"))
        ai_tokens = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "PerplexityBot", "Google-Extended", "Applebot-Extended", "CCBot", "Bytespider"]
        named = {t: any(t.lower() in [a.lower() for a in g["agents"]] for g in groups) for t in ai_tokens}
        self.facts("robots", ai_crawler_groups=named)
        if r.headers.get("content-type", "").split(";")[0].strip() != "text/plain":
            self.add("robots", finding("robots-content-type", "Low", f"robots.txt content-type is {r.headers.get('content-type')}"))

    def check_sitemap(self):
        r, hops = follow(self.u("/sitemap.xml"), **self.kw)
        self.facts("sitemap", status=r.status, hops=hops, content_type=r.headers.get("content-type"))
        if r.status != 200:
            sev = "High"
            self.add("sitemap", finding("sitemap-not-200", sev,
                     f"/sitemap.xml returned {r.status}. Odoo returns 404 when the sitemap would be empty (no indexable page or route).", r.as_dict()))
            return
        urls, children, err = parse_sitemap(r.body)
        if err:
            self.add("sitemap", finding("sitemap-invalid-xml", "High", "Sitemap is not valid XML.", err))
            return
        child_info = []
        for c in children[:20]:
            cr = fetch(c, **self.kw)
            cu, _, cerr = parse_sitemap(cr.body) if cr.status == 200 else ([], [], f"status {cr.status}")
            child_info.append({"url": c, "status": cr.status, "urls": len(cu), "error": cerr})
            urls.extend(cu)
        locs = [x["loc"] for x in urls]
        self.sitemap_urls = locs
        hosts = sorted({hostkey(urllib.parse.urlsplit(l)) for l in locs}, key=str)
        lastmod = sum(1 for x in urls if x.get("lastmod"))
        prio = sum(1 for x in urls if x.get("priority"))
        paths = [urllib.parse.urlsplit(l).path for l in locs]
        lang_prefixed = [p for p in paths if re.match(r"^/[a-z]{2}(?:_[A-Za-z0-9]{2,4})?/", p) and not p.startswith(("/shop/", "/blog/", "/web/", "/event/"))]
        kinds = {"products": sum(1 for p in paths if PRODUCT_RE.match(p)),
                 "shop_categories": sum(1 for p in paths if "/shop/category/" in p),
                 "blog_posts": sum(1 for p in paths if BLOGPOST_RE.search(p)),
                 "website_info": sum(1 for p in paths if p.rstrip("/") == "/website/info")}
        self.facts("sitemap", kind="index" if children else "urlset", children=child_info, url_count=len(locs),
                   hosts=hosts, lastmod_count=lastmod, priority_count=prio, kinds=kinds,
                   language_prefixed_urls=len(lang_prefixed),
                   odoo_cache_note="Odoo caches the generated sitemap as ir.attachment for 12 hours (SITEMAP_CACHE_TIME); changes appear after that or after deleting the cached /sitemap-<website>-<hash>*.xml attachments.")
        if hosts and any(h != self.host for h in hosts):
            self.add("sitemap", finding("sitemap-other-host", "High", f"Sitemap lists URLs on {hosts}, not only {self.host}. Odoo builds <loc> from the request host, so this means a proxy rewrites Host or the sitemap is served from a cache.", hosts))
        if kinds["website_info"]:
            self.add("sitemap", finding("sitemap-website-info", "Medium", "/website/info (lists installed apps) is in the sitemap. On 17-19 Odoo adds it when the 'website_info' and 'show_website_info' views are active.", versions="17-19",
                                        fix="Disable the 'Show Website Info' view (website.show_website_info) or archive website.website_info."))
        if self.langs and not lang_prefixed:
            self.add("sitemap", finding("sitemap-default-language-only", "Info",
                     "The site has several languages but the sitemap lists only default-language URLs. That is standard Odoo behaviour (sitemap functions run in the default language); translated URLs are discovered through hreflang links in each page head."))
        # sample status checks
        checked = []
        for loc in random.Random(7).sample(locs, min(self.sample, len(locs))):
            fr = fetch(loc, **self.kw)
            checked.append({"url": loc, "status": fr.status, "location": fr.location})
            if fr.status != 200:
                self.add("sitemap", finding("sitemap-url-not-200", "High", f"Sitemap URL returns {fr.status}.", {"url": loc, "location": fr.location}))
            elif fr.status == 200:
                pg = parse_page(fr.text)
                robots = ",".join(pg.meta(name="robots")).lower()
                if "noindex" in robots:
                    self.add("sitemap", finding("sitemap-url-noindex", "High", "Sitemap URL carries meta robots noindex.", {"url": loc, "robots": robots}))
                can = pg.canonical()
                if can and path_q(can[0]) != path_q(loc):
                    self.add("sitemap", finding("sitemap-url-not-canonical", "Medium", "Sitemap URL is not its own canonical.", {"url": loc, "canonical": can[0]}))
        self.facts("sitemap", sample_checked=checked)

    def head_of(self, path_or_url):
        url = path_or_url if path_or_url.startswith("http") else self.u(path_or_url)
        r, hops = follow(url, **self.kw)
        if r.status != 200:
            return {"url": url, "status": r.status, "hops": hops}, None
        pg = parse_page(r.text)
        info = {"url": url, "final": r.url, "status": r.status, "hops": hops if len(hops) > 1 else [],
                "title": (pg.title or "").strip()[:200], "h1": pg.h1[:3],
                "canonical": pg.canonical(), "robots": pg.meta(name="robots"),
                "x_robots_tag": r.headers.get("x-robots-tag"),
                "description": (pg.meta(name="description") or [None])[0],
                "hreflang": pg.hreflangs(), "og_image": pg.meta(prop="og:image"),
                "jsonld_types": jsonld_types(pg.jsonld()), "microdata_types": pg.itemtypes[:10]}
        return info, pg

    def check_head(self, extra_pages):
        pages = ["/", "/shop", "/shop?order=list_price+desc", "/shop/page/2", "/blog", "/contactus"] + list(extra_pages)
        results = []
        for p in pages:
            info, pg = self.head_of(p)
            results.append(info)
            if pg is None:
                continue
            can = info["canonical"]
            if len(can) == 0:
                self.add("head", finding("canonical-missing", "High", "No rel=canonical. Odoo's website.layout always outputs one for public visitors, so the page does not use website.layout or the head was overridden.", info["url"], ref="code-rules.md#OC10"))
            elif len(can) > 1:
                self.add("head", finding("canonical-duplicate", "High", "More than one rel=canonical: a custom template or 'Custom <head> code' adds a second one.", {"url": info["url"], "canonicals": can}, ref="code-rules.md#OC11"))
            else:
                ch = urllib.parse.urlsplit(can[0])
                if ch.hostname and hostkey(ch) != self.host:
                    self.add("head", finding("canonical-other-host", "High",
                             f"Canonical points to host {hostkey(ch)}. Odoo builds it from website.get_base_url(): the Website 'Domain' setting, else the web.base.url system parameter. "
                             "Odoo also leaves hreflang out of every page whose canonical is not the requested URL, so a multi-language site shows none.",
                             {"url": info["url"], "canonical": can[0]},
                             fix="Set Website > Configuration > Settings > Domain to the public URL (and/or freeze web.base.url with web.base.url.freeze)."))
                if ch.scheme == "http" and self.base.startswith("https"):
                    self.add("head", finding("canonical-http", "High", "Canonical uses http:// on an https site: set the website Domain with https:// (or fix web.base.url).", can[0]))
                if "?" in p and ch.query:
                    self.add("head", finding("canonical-keeps-params", "Medium", "Canonical of a sort/filter URL keeps its query string.", {"url": info["url"], "canonical": can[0]}))
            if len(pg.h1) != 1 and p in ("/", "/shop", "/blog"):
                self.add("head", finding("h1-count", "Low" if pg.h1 else "Medium", f"{len(pg.h1)} <h1> on {p}.", pg.h1[:3]))
            if not info["description"]:
                self.add("head", finding("meta-description-missing", "Medium", f"No meta description on {p}.",
                         fix="Set it in the editor: Site > Optimize SEO (or the record's SEO fields: website_meta_description).", ref="where-to-fix.md#meta"))
            robots = ",".join(info["robots"] or []).lower()
            if p == "/shop/page/2":
                expected = self.v() >= 19
                has = "noindex" in robots
                self.facts("head", pagination_noindex=has)
                if expected and has:
                    self.add("head", finding("pagination-noindex", "Info",
                             "Paginated listing pages (page 2+) carry meta noindex. This is built into Odoo 19+ (website.layout no_index when pager page != 1). Products on deep pages are still found through the sitemap; keep them there.",
                             versions="19-20"))
                elif expected and not has:
                    self.add("head", finding("pagination-noindex-overridden", "Info", "Odoo 19+ normally puts noindex on page 2+ of listings; this site does not (custom override?)."))
            elif "noindex" in robots and p in ("/", "/shop", "/blog"):
                self.add("head", finding("key-page-noindex", "Critical", f"{p} has meta robots noindex.", robots,
                         fix="Check Website > Configuration > Settings > Domain (domain mismatch adds noindex to every page) and the page's 'Indexed' toggle (website_indexed)."))
            if not info["og_image"] and p == "/":
                self.add("head", finding("og-image-missing", "Low", "No og:image on the homepage.",
                         fix="Set a social preview image in Site > Optimize SEO, or a default image on the website (social_default_image)."))
        self.facts("head", pages=results)
        # hreflang reciprocity on the homepage
        home = next((x for x in results if x["url"].rstrip("/") == self.base and x.get("status") == 200), None)
        if home and home.get("hreflang"):
            self.check_hreflang(home)

    def check_hreflang(self, page):
        alts = page["hreflang"]
        codes = [a["hreflang"] for a in alts]
        self.facts("hreflang", home=alts)
        if "x-default" not in codes:
            self.add("hreflang", finding("hreflang-no-x-default", "Medium", "hreflang set without x-default (Odoo adds it by default)."))
        bad = [c for c in codes if c != "x-default" and not re.match(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,4})?$", c or "")]
        if bad:
            self.add("hreflang", finding("hreflang-bad-code", "High", "Invalid hreflang codes.", bad))
        selfref = any(norm(a["href"]) == norm(page.get("final") or page["url"]) for a in alts if a["hreflang"] != "x-default")
        if not selfref:
            self.add("hreflang", finding("hreflang-no-self", "Medium", "Page does not list itself in its hreflang set.", alts))
        for a in alts:
            if a["hreflang"] == "x-default":
                continue
            info, pg = self.head_of(a["href"])
            if pg is None:
                self.add("hreflang", finding("hreflang-target-not-200", "High", f"hreflang target returns {info.get('status')}.", a))
                continue
            back = {norm(x["href"]) for x in pg.hreflangs()}
            if norm(page.get("final") or page["url"]) not in back:
                self.add("hreflang", finding("hreflang-not-reciprocal", "High", "Alternate page does not link back.", {"from": page["url"], "to": a["href"]}))
            if pg.canonical() and norm(pg.canonical()[0]) != norm(a["href"]):
                self.add("hreflang", finding("hreflang-target-not-canonical", "High", "hreflang target is not its own canonical.", {"href": a["href"], "canonical": pg.canonical()[0]}))

    def check_products(self):
        prods = [l for l in self.sitemap_urls if PRODUCT_RE.match(urllib.parse.urlsplit(l).path)]
        if not prods:
            r = fetch(self.u("/shop"), **self.kw)
            if r.status == 200:
                pg = parse_page(r.text)
                prods = [self.u(a["href"]) for a in pg.anchors if a["href"] and PRODUCT_RE.match(urllib.parse.urlsplit(a["href"]).path)]
        if not prods:
            self.facts("products", note="No product URL found (eCommerce not installed, shop restricted, or not in sitemap).")
            return
        url = prods[0]
        info, pg = self.head_of(url)
        self.facts("products", sample_product=info)
        if pg is None:
            self.add("products", finding("product-not-200", "High", f"Product page returns {info.get('status')}.", url))
            return
        blocks = pg.jsonld()
        types = jsonld_types(blocks)
        products = find_nodes(blocks, "Product") + find_nodes(blocks, "ProductGroup")
        micro = [t for t in pg.itemtypes if t and t.rstrip("/").endswith("Product")]
        self.facts("products", jsonld_types=types, microdata_product=len(micro))
        v = self.v()
        if v in (17, 18):
            if not micro and not products:
                self.add("products", finding("product-no-markup", "High", "No Product markup. Odoo 17/18 output microdata (itemtype=http://schema.org/Product) on product pages; a custom template removed it.", versions="17-18"))
            if micro and not products:
                self.add("products", finding("product-microdata-only", "Medium",
                         "Odoo 17/18 product pages use microdata (Product + Offer with price and priceCurrency only: no availability, brand, sku/gtin, shipping or return policy). Google accepts microdata, but merchant listing fields are missing. Odoo 19 moved to JSON-LD; Odoo 20 adds availability, sku and gtin.",
                         versions="17-18", fix="Extend Odoo's microdata in a custom module (fix-patterns.md#product-markup-17-18 adds sku, gtin and availability) or upgrade. Do not add a JSON-LD Product block next to the microdata."))
        elif v == 19:
            if not products:
                self.add("products", finding("product-no-jsonld", "High", "Odoo 19 outputs Product/ProductGroup JSON-LD (product_markup_data) on product pages; none found.", versions="19"))
        elif v >= 20:
            if not products:
                self.add("products", finding("product-no-jsonld", "High", "Odoo 20 outputs a JSON-LD @graph with Product/ProductGroup on product pages; none found.", versions="20"))
            if "BreadcrumbList" not in types:
                self.add("products", finding("product-no-breadcrumb-jsonld", "Low", "Odoo 20 normally adds BreadcrumbList to the product @graph.", versions="20"))
        if len(products) > 1 and not any("hasVariant" in p for p in products):
            self.add("products", finding("product-duplicate-jsonld", "High", "Several Product nodes on one product page: a custom module or 'Custom <head> code' adds a second Product block next to Odoo's.", types))
        for p in products[:3]:
            offers = p.get("offers")
            if isinstance(p.get("hasVariant"), list) and p["hasVariant"]:
                offers = p["hasVariant"][0].get("offers")
            if isinstance(offers, list):
                offers = offers[0] if offers else None
            if not offers:
                self.add("products", finding("product-no-offer", "Medium", "Product markup without offers (price hidden, zero price, or 'Prevent sale of zero-priced product').", p.get("name")))
            elif isinstance(offers, dict) and "availability" not in offers:
                self.add("products", finding("offer-no-availability", "Medium",
                         "Offer has no availability. Odoo 17-19 never output it; Odoo 20 outputs it only for storable variants.",
                         versions="17-20", fix="See fix-patterns.md#product-markup (extend the markup for your version with availability, and shipping/return details from your real policies)."))
            img = p.get("image")
            if isinstance(img, str) and img.startswith("/"):
                self.add("products", finding("product-image-relative", "Medium", "Product image URL in markup is relative.", img))
        if micro and products:
            self.add("products", finding("product-microdata-and-jsonld", "Low", "Both microdata and JSON-LD describe the product: keep one source of truth.", {"micro": micro, "jsonld": types}))
        # URL variants
        path = urllib.parse.urlsplit(url).path
        slug = path.rstrip("/").rsplit("/", 1)[-1]
        legacy, hops = follow(self.u(f"/shop/product/{slug}"), **self.kw)
        self.facts("products", legacy_product_url_hops=hops)
        if hops and hops[0]["status"] == 200:
            lp = parse_page(legacy.text)
            if not lp.canonical() or norm(lp.canonical()[0]) != norm(url):
                self.add("products", finding("legacy-product-url-200", "Medium", "/shop/product/<slug> answers 200 without canonical to /shop/<slug>.", hops))
        elif hops and hops[0]["status"] not in (301, 308):
            self.add("products", finding("legacy-product-url-redirect-type", "Low", f"/shop/product/<slug> answers {hops[0]['status']} (Odoo uses 301).", hops))
        cats = [l for l in self.sitemap_urls if "/shop/category/" in l]
        if cats and self.v() >= 19:
            m = CATEGORY_RE.search(cats[0])
            if m:
                variant = self.u(f"/shop/{m.group(1)}/{slug}")
                r0 = fetch(variant, **self.kw)
                self.facts("products", category_path_probe={"url": variant, "status": r0.status, "location": r0.location})
                if r0.status == 200:
                    cp = parse_page(r0.text)
                    can = cp.canonical()
                    if not can or "/shop/" + m.group(1) + "/" in can[0]:
                        self.add("products", finding("category-product-url-self-canonical", "High",
                                 "A /shop/<category>/<product> URL answers 200 and its canonical keeps the category, so every category path is a duplicate. Odoo 19 strips the category in website._get_canonical_url; Odoo 20 redirects (301).",
                                 {"url": variant, "canonical": can}, versions="19-20"))
        # 404 for unknown product
        r404 = fetch(self.u("/shop/odoo-seo-probe-missing-987654321"), **self.kw)
        self.facts("products", missing_product_status=r404.status)
        if r404.status == 200:
            self.add("products", finding("missing-product-soft-404", "High", "An unknown product URL answers 200 (soft 404).", r404.as_dict()))

    def check_lazy(self):
        targets = ["/"]
        prods = [l for l in self.sitemap_urls if PRODUCT_RE.match(urllib.parse.urlsplit(l).path)]
        if prods:
            targets.append(prods[0])
        rows = []
        for t in targets:
            r, _ = follow(t if t.startswith("http") else self.u(t), **self.kw)
            if r.status != 200:
                continue
            pg = parse_page(r.text)
            main_imgs = [i for i in pg.imgs if i.get("_in_main")]
            first = main_imgs[0] if main_imgs else None
            lazy_total = sum(1 for i in pg.imgs if i.get("loading") == "lazy")
            no_alt = [i.get("src", "")[:120] for i in pg.imgs if "alt" not in i]
            no_dims = sum(1 for i in pg.imgs if not (i.get("width") and i.get("height")))
            rows.append({"url": r.url, "images": len(pg.imgs), "lazy": lazy_total, "missing_alt": len(no_alt),
                         "missing_dimensions": no_dims, "first_main_image": {k: first.get(k) for k in ("src", "loading", "fetchpriority", "width", "height", "alt")} if first else None})
            if first and first.get("loading") == "lazy":
                self.add("lazy", finding("lcp-candidate-lazy", "Medium",
                         "The first image of the main content has loading=\"lazy\". Odoo's website QWeb adds loading=\"lazy\" to every <img> that has no loading attribute (website/models/ir_qweb.py, all versions 17-20), including the hero or main product image, which delays LCP.",
                         {"url": r.url, "src": first.get("src")}, versions="17-20",
                         fix="Give the above-the-fold image loading=\"eager\" and fetchpriority=\"high\" in its template (inherit the view; see fix-patterns.md#lcp-image)."))
            if no_alt:
                self.add("lazy", finding("images-missing-alt", "Low", f"{len(no_alt)} <img> without alt on {r.url}.", no_alt[:10],
                         fix="Images placed in the editor: double-click > Image > Description (alt). Product images: alt comes from the product name in standard templates."))
        self.facts("lazy", pages=rows)

    def check_exposure(self):
        rows = {}
        for path in ["/website/info", "/web/database/manager", "/web/database/selector", "/web/login", "/odoo", "/web"]:
            r = fetch(self.u(path), **self.kw)
            rows[path] = {"status": r.status, "location": r.location}
            if path == "/website/info" and r.status == 200:
                pg = parse_page(r.text)
                noindex = "noindex" in ",".join(pg.meta(name="robots")).lower()
                rows[path]["noindex"] = noindex
                self.add("exposure", finding("website-info-public", "Medium" if not noindex else "Low",
                         "/website/info is public and lists installed apps and versions (information disclosure). Odoo 20 marks it noindex,nofollow; 17-19 do not and may list it in the sitemap.",
                         {"noindex": noindex}, fix="Archive the 'website.website_info' view or deactivate 'Show Website Info' (website.show_website_info)."))
            if path in ("/web/database/manager", "/web/database/selector") and r.status == 200:
                self.add("exposure", finding("db-manager-public", "High",
                         f"{path} is reachable: database listing/management is enabled (list_db). Security issue, and a crawlable non-content page.",
                         fix="Set list_db = False in the Odoo config (and/or block /web/database/* at the proxy)."))
            if path == "/web/login" and r.status == 200:
                pg = parse_page(r.text)
                rows[path]["robots_meta"] = pg.meta(name="robots")
        self.facts("exposure", endpoints=rows)

    def check_llms(self):
        r = fetch(self.u("/llms.txt"), **self.kw)
        self.facts("llms", status=r.status, bytes=len(r.body), head=r.text[:500] if r.status == 200 else None)
        if self.v() >= 20:
            if r.status != 200:
                self.add("llms", finding("llms-empty-odoo20", "Low",
                         "Odoo 20 serves /llms.txt from Website > Configuration > Settings > 'Edit llms.txt' (website.llms_txt); it is empty, so the route returns 404. Optional: llms.txt is not used by Google Search.",
                         versions="20"))
        elif r.status == 200:
            self.facts("llms", note="Served by a custom module or proxy (Odoo 17-19 have no llms.txt route).")

    def check_errors(self):
        token = "".join(random.choice(string.ascii_lowercase) for _ in range(10))
        r = fetch(self.u(f"/odoo-seo-probe-{token}"), **self.kw)
        self.facts("errors", random_path_status=r.status)
        if r.status == 200:
            self.add("errors", finding("soft-404", "High", "A random URL answers 200 (soft 404).", r.as_dict()))
        elif r.status in (301, 302, 303, 307, 308):
            self.add("errors", finding("404-redirects", "Medium", f"Unknown URLs redirect ({r.status} to {r.location}) instead of answering 404. Check website.rewrite records or a catch-all route.", r.as_dict()))

    def check_urls(self):
        rows = {}
        r = fetch(self.u("//shop"), **self.kw)
        rows["//shop"] = {"status": r.status, "location": r.location}
        if self.langs:
            default = None
            codes = [h["hreflang"] for h in self.langs]
            # the language whose URL has no prefix is the default one
            for h in self.langs:
                pth = urllib.parse.urlsplit(h["href"]).path
                if not re.match(r"^/[a-z]{2}(?:_[A-Za-z0-9]{2,4})?(?:/|$)", pth):
                    default = h["hreflang"]
            rows["languages"] = codes
            rows["default_language_hreflang"] = default
            if default:
                code = default.split("-")[0]
                rr = fetch(self.u(f"/{code}/"), **self.kw)
                rr2 = fetch(self.u(f"/{code}"), **self.kw)
                rows[f"/{code}/"] = {"status": rr.status, "location": rr.location}
                rows[f"/{code}"] = {"status": rr2.status, "location": rr2.location}
                if rr2.status == 200:
                    self.add("urls", finding("default-lang-prefix-200", "Medium", f"/{code} answers 200: the default language is reachable with its prefix (duplicate of /). Odoo normally redirects it.", rows[f"/{code}"]))
                elif rr2.status == 303:
                    self.add("urls", finding("default-lang-prefix-303", "Info",
                             f"/{code}/... redirects to the unprefixed URL with 303 (temporary). This is standard Odoo behaviour in 17-20 (redirect_query default); harmless unless such URLs were indexed or linked, in which case add 301 website.rewrite records for the important ones.",
                             rows[f"/{code}"]))
        rr = fetch(self.u("/shop/"), **self.kw)
        rows["/shop/"] = {"status": rr.status, "location": rr.location}
        self.facts("urls", probes=rows)

    def run(self, checks, extra_pages):
        order = [c for c in ALL_CHECKS if c in checks]
        if "detect" not in order:
            order.insert(0, "detect")
        if any(c in order for c in ("products", "lazy")) and "sitemap" not in order:
            order.insert(order.index("detect") + 1, "sitemap")
        for c in order:
            try:
                if c == "head":
                    self.check_head(extra_pages)
                else:
                    getattr(self, f"check_{c}")()
            except Exception as e:  # keep going; report the crash
                self.add(c, finding("check-crashed", "Info", f"{c} check failed: {type(e).__name__}: {e}"))
        sev_order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}
        self.out["findings"] = aggregate(self.out["findings"])
        self.out["findings"].sort(key=lambda f: sev_order[f["severity"]])
        self.out["summary"] = {s: sum(1 for f in self.out["findings"] if f["severity"] == s) for s in sev_order}
        return self.out


# ------------------------------------------------------------------ parsers
def hostkey(p):
    """Host of a urlsplit result, with the port when it is not the scheme's default."""
    if not p.hostname:
        return None
    try:
        port = p.port
    except ValueError:
        port = None
    if port and port != {"http": 80, "https": 443}.get(p.scheme):
        return f"{p.hostname.lower()}:{port}"
    return p.hostname.lower()


def norm(u):
    if not u:
        return u
    p = urllib.parse.urlsplit(u)
    path = p.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    return f"{p.scheme}://{(p.hostname or '').lower()}{(':' + str(p.port)) if p.port else ''}{path}" + (f"?{p.query}" if p.query else "")


def path_q(u):
    p = urllib.parse.urlsplit(u or "")
    path = p.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    return path + (f"?{p.query}" if p.query else "")


def aggregate(findings):
    """Merge repeated findings (same check + id) into one with all evidence."""
    merged, index = [], {}
    for f in findings:
        key = (f.get("check"), f["id"])
        if key not in index:
            g = dict(f)
            g["count"] = 1
            g["examples"] = [f.get("evidence")] if f.get("evidence") is not None else []
            g.pop("evidence", None)
            index[key] = g
            merged.append(g)
        else:
            g = index[key]
            g["count"] += 1
            if f.get("evidence") is not None and len(g["examples"]) < 10:
                g["examples"].append(f.get("evidence"))
            order = ["Critical", "High", "Medium", "Low", "Info"]
            if order.index(f["severity"]) < order.index(g["severity"]):
                g["severity"] = f["severity"]
    return merged


def parse_robots(txt):
    groups, cur, last_was_agent = [], None, False
    for line in txt.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        k, v = [x.strip() for x in line.split(":", 1)]
        k = k.lower()
        if k == "user-agent":
            if cur is None or not last_was_agent:
                cur = {"agents": [], "allow": [], "disallow": []}
                groups.append(cur)
            cur["agents"].append(v)
            last_was_agent = True
        elif k in ("allow", "disallow") and cur is not None:
            if v:
                cur[k].append(v)
            last_was_agent = False
        else:
            last_was_agent = False
    return groups


def parse_sitemap(body):
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        return [], [], str(e)
    urls, children = [], []
    if root.tag.endswith("sitemapindex"):
        for sm in root.iter(SM_NS + "sitemap"):
            loc = sm.findtext(SM_NS + "loc")
            if loc:
                children.append(loc.strip())
    else:
        for u in root.iter(SM_NS + "url"):
            loc = u.findtext(SM_NS + "loc")
            if loc:
                urls.append({"loc": loc.strip(), "lastmod": u.findtext(SM_NS + "lastmod"),
                             "priority": u.findtext(SM_NS + "priority")})
    return urls, children, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("--version", type=int, choices=[17, 18, 19, 20], help="Odoo major version (detected when omitted)")
    ap.add_argument("--site-role", default="unknown", choices=["production", "staging", "unknown"])
    ap.add_argument("--checks", default="all", help="comma list: " + ",".join(ALL_CHECKS))
    ap.add_argument("--pages", action="append", default=[], help="extra path or URL for the head check (repeatable)")
    ap.add_argument("--sample", type=int, default=10, help="sitemap URLs to status-check (default 10)")
    ap.add_argument("--timeout", type=int, default=20)
    ap.add_argument("--insecure", action="store_true", help="skip TLS verification (self-signed staging only)")
    ap.add_argument("--no-rpc", action="store_true", help="skip the /web/webclient/version_info JSON-RPC call")
    a = ap.parse_args()
    checks = ALL_CHECKS if a.checks == "all" else [c.strip() for c in a.checks.split(",") if c.strip()]
    unknown = set(checks) - set(ALL_CHECKS)
    if unknown:
        ap.error(f"unknown checks: {sorted(unknown)}")
    p = Probe(a.url, a.version, a.site_role, a.timeout, a.sample, a.insecure, rpc=not a.no_rpc)
    dump(p.run(checks, a.pages))


if __name__ == "__main__":
    main()
