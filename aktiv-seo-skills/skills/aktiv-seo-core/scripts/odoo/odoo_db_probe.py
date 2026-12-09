#!/usr/bin/env python3
"""Read-only SEO probe of an Odoo 17/18/19/20 database (staging copy).

Safety:
  * Every session runs with default_transaction_read_only=on and a statement
    timeout; only SELECT statements are sent.
  * Refuses to run without --staging-confirmed: ask the user first whether the
    database is a staging/backup copy. Do not run it on production unless the
    user explicitly says so (then pass --staging-confirmed --production-ok).
  * Password: PGPASSWORD env var or ~/.pgpass only (never on the command line).
Uses the `psql` client (no Python driver needed). Standard library only.

Usage:
  python3 odoo_db_probe.py --db acme_staging [--host localhost] [--port 5432]
      [--user odoo] [--website-id 1] --staging-confirmed [--json]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from odoo_common import dump, finding  # noqa: E402


class DB:
    def __init__(self, a):
        self.args = ["psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-d", a.db]
        if a.host:
            self.args += ["-h", a.host]
        if a.port:
            self.args += ["-p", str(a.port)]
        if a.user:
            self.args += ["-U", a.user]
        self.env = dict(os.environ)
        self.env["PGOPTIONS"] = (self.env.get("PGOPTIONS", "") +
                                 " -c default_transaction_read_only=on -c statement_timeout=60000").strip()
        self.env.setdefault("PGCONNECT_TIMEOUT", "10")
        self.cols = {}

    def q(self, sql):
        if not re.match(r"^\s*(select|with)\b", sql, re.I):
            raise ValueError("only SELECT/WITH queries are allowed")
        wrapped = f"select coalesce(json_agg(t), '[]'::json) from ({sql}) t"
        r = subprocess.run(self.args + ["-c", wrapped], capture_output=True, text=True, env=self.env, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip()[:500])
        out = r.stdout.strip()
        return json.loads(out) if out else []

    def columns(self, table):
        if table not in self.cols:
            rows = self.q(f"select column_name from information_schema.columns where table_schema='public' and table_name='{table}'")
            self.cols[table] = {r["column_name"] for r in rows}
        return self.cols[table]

    def has(self, table, col=None):
        c = self.columns(table)
        return bool(c) if col is None else col in c


def tr(field, lang):
    """SQL for a translated jsonb field in `lang` with Odoo's en_US fallback."""
    return f"nullif(trim(coalesce({field}->>'{lang}', {field}->>'en_US')), '')"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", required=True)
    ap.add_argument("--host")
    ap.add_argument("--port", type=int)
    ap.add_argument("--user")
    ap.add_argument("--website-id", type=int, help="limit to one website (default: all)")
    ap.add_argument("--staging-confirmed", action="store_true", help="the user confirmed this is NOT the live production database")
    ap.add_argument("--production-ok", action="store_true", help="the user explicitly allowed read-only queries on production")
    ap.add_argument("--limit", type=int, default=50, help="max example rows per finding")
    a = ap.parse_args()
    if not a.staging_confirmed:
        print(json.dumps({"error": "refused: ask the user whether this database is a staging/backup copy, then rerun with --staging-confirmed"}))
        sys.exit(2)
    if not shutil.which("psql"):
        print(json.dumps({"error": "psql client not found; install the PostgreSQL client or skip the database probe"}))
        sys.exit(2)
    db = DB(a)
    out = {"meta": {"db": a.db, "read_only": True}, "facts": {}, "findings": []}
    F = out["findings"]
    L = a.limit

    try:
        base = db.q("select latest_version from ir_module_module where name='base'")
    except Exception as e:
        print(json.dumps({"error": f"cannot query database: {e}"}))
        sys.exit(2)
    ver = (base[0]["latest_version"] if base else "") or ""
    m = re.match(r"^(?:saas~)?(\d+)\.", ver)
    major = int(m.group(1)) if m else None
    out["meta"]["odoo_base_version"] = ver
    out["meta"]["odoo_major"] = major

    mods = db.q("select name, latest_version, state from ir_module_module where state in ('installed','to upgrade','to install') "
                "and (name like 'website%%' or name like 'theme_%%' or name in ('http_routing','product','sale','html_editor','web_editor')) order by name")
    out["facts"]["website_modules"] = mods
    if not any(x["name"] == "website" for x in mods):
        F.append(finding("DB00", "Info", "The website module is not installed in this database."))
        dump(out)
        return

    # ------------------------------------------------------------ websites
    wcols = db.columns("website")
    opt = [c for c in ("homepage_url", "cdn_activated", "cdn_url", "cookies_bar", "block_third_party_domains",
                       "auto_redirect_lang", "has_social_default_image", "google_search_console", "google_analytics_key",
                       "plausible_site") if c in wcols]
    sel = ", ".join(f"w.{c}" for c in opt)
    llms = ", w.llms_txt" if "llms_txt" in wcols else ""
    wfilter = f"where w.id = {int(a.website_id)}" if a.website_id else ""
    websites = db.q(f"select w.id, w.name, w.domain, l.code as default_lang, l.url_code as default_url_code, "
                    f"w.robots_txt, w.custom_code_head, w.custom_code_footer{', ' + sel if sel else ''}{llms} "
                    f"from website w join res_lang l on l.id=w.default_lang_id {wfilter} order by w.id")
    langs = db.q("select r.website_id, l.code, l.url_code, l.active from website_lang_rel r join res_lang l on l.id=r.lang_id order by 1,2")
    params = db.q("select key, value from ir_config_parameter where key in ('web.base.url','web.base.url.freeze','report.url','website.google_maps_api_key') ")
    pmap = {p["key"]: p["value"] for p in params}
    out["facts"]["config_parameters"] = {k: (v if k != "website.google_maps_api_key" else "<set>") for k, v in pmap.items()}
    wl = defaultdict(list)
    for r in langs:
        wl[r["website_id"]].append(r)
    for w in websites:
        wid = w["id"]
        rob = w.pop("robots_txt") or ""
        head = w.pop("custom_code_head") or ""
        foot = w.pop("custom_code_footer") or ""
        llm = w.pop("llms_txt", None)
        w["languages"] = [f"{x['code']} (/{x['url_code']})" + ("" if x["active"] else " INACTIVE") for x in wl[wid]]
        w["robots_txt_custom"] = rob[:3000]
        w["custom_code_head_bytes"] = len(head)
        w["custom_code_footer_bytes"] = len(foot)
        if llm is not None:
            w["llms_txt_bytes"] = len(llm or "")
        for k in ("google_search_console", "google_analytics_key", "plausible_site"):
            if k in w:
                w[k] = bool(w[k])
        if not w.get("domain"):
            base_url = pmap.get("web.base.url", "")
            sev = "High" if re.search(r"localhost|127\.0\.0\.1|:8069|staging|test|dev", base_url or "", re.I) else "Medium"
            F.append(finding("DB01", sev, f"Website {wid} '{w['name']}' has no Domain. Canonical, hreflang, sitemap host and Open Graph URLs then come from web.base.url ({base_url!r}).",
                             {"website": wid, "web.base.url": base_url, "freeze": pmap.get("web.base.url.freeze")},
                             fix="Website > Configuration > Settings > Domain = https://www.your-domain.com"))
        elif not str(w["domain"]).startswith("https://"):
            F.append(finding("DB02", "Medium", f"Website {wid} Domain {w['domain']!r} has no https:// scheme: canonical/hreflang URLs may be built with http://.", {"website": wid}))
        for tag, what, sev in ((r"rel=['\"]?canonical", "rel=canonical", "High"), (r"name=['\"]?robots", "meta robots", "High"),
                               (r"ld\+json", "JSON-LD", "Medium"), (r"hreflang", "hreflang", "High"), (r"noindex", "noindex", "High")):
            if re.search(tag, head, re.I):
                F.append(finding("DB03", sev, f"Website {wid} 'Custom <head> code' contains {what}; website.layout already outputs it, so pages may get duplicates or a site-wide noindex.",
                                 {"website": wid, "snippet": head[:300]}, fix="Website > Configuration > Settings > Custom Code (head): remove it or move it into a module."))
        if re.search(r"(?im)^\s*disallow:\s*/\s*$", rob):
            F.append(finding("DB04", "Critical", f"Website {wid} custom robots.txt contains 'Disallow: /'.", {"website": wid}))
        if re.search(r"(?im)^\s*user-agent:\s*\*", rob):
            F.append(finding("DB05", "Low", f"Website {wid} custom robots.txt opens its own 'User-agent: *' group: Odoo's template already starts with 'User-agent: *' before the custom block, so crawlers read two groups for *, which they merge.",
                             {"website": wid}))
        if len(wl[wid]) > 1 and w.get("auto_redirect_lang"):
            F.append(finding("DB06", "Info", f"Website {wid} redirects visitors by browser language (auto_redirect_lang). Odoo skips this for bots, so crawlers still see the default-language URL.", {"website": wid}))
        if "cdn_activated" in w and w["cdn_activated"] and not w.get("cdn_url"):
            F.append(finding("DB07", "Medium", f"Website {wid} has CDN enabled without a CDN URL.", {"website": wid}))
        if "llms_txt_bytes" in w and not w["llms_txt_bytes"]:
            F.append(finding("DB08", "Info", f"Website {wid}: llms.txt is empty, so /llms.txt answers 404 (Odoo 20 feature; optional).", {"website": wid}))
    out["facts"]["websites"] = websites
    wids = [w["id"] for w in websites]
    deflang = {w["id"]: w["default_lang"] for w in websites}
    wl_sql = ",".join(str(i) for i in wids) or "0"

    # ------------------------------------------------------------ redirects
    rew = db.q(f"select id, name, url_from, url_to, redirect_type, website_id, active from website_rewrite "
               f"where active and (website_id is null or website_id in ({wl_sql})) order by id")
    types = Counter(r["redirect_type"] for r in rew)
    out["facts"]["redirects"] = {"active": len(rew), "by_type": dict(types)}
    t302 = [r for r in rew if r["redirect_type"] == "302"]
    if t302:
        F.append(finding("DB10", "Medium", f"{len(t302)} active redirect(s) are 302 (temporary). For permanent moves use 301 or 308.",
                         [{k: r[k] for k in ("url_from", "url_to")} for r in t302[:L]],
                         fix="Website > Configuration > Redirects (debug mode on 17-19): set Type to 301."))
    frm = defaultdict(list)
    for r in rew:
        if r["redirect_type"] in ("301", "302", "308") and r["url_from"]:
            frm[(r["website_id"], r["url_from"].rstrip("/") or "/")].append(r)
    chains, loops = [], []
    for r in rew:
        if r["redirect_type"] not in ("301", "302", "308") or not r["url_to"]:
            continue
        nxt = frm.get((r["website_id"], r["url_to"].rstrip("/") or "/")) or frm.get((None, r["url_to"].rstrip("/") or "/"))
        if nxt:
            if any((n["url_to"] or "").rstrip("/") == (r["url_from"] or "").rstrip("/") for n in nxt):
                loops.append({"a": r["url_from"], "b": r["url_to"]})
            else:
                chains.append({"from": r["url_from"], "via": r["url_to"], "to": nxt[0]["url_to"]})
    if chains:
        F.append(finding("DB11", "Medium", f"{len(chains)} redirect chain(s): the target of one redirect is itself redirected.", chains[:L],
                         fix="Point each redirect straight at the final URL."))
    if loops:
        F.append(finding("DB12", "High", f"{len(loops)} redirect loop(s).", loops[:L]))
    dups = [k for k, v in frm.items() if len(v) > 1]
    if dups:
        F.append(finding("DB13", "Low", f"{len(dups)} URL(s) have several active redirects; Odoo uses the first match.", [k[1] for k in dups[:L]]))
    nodest = [r for r in rew if r["redirect_type"] in ("301", "302") and not r["url_to"]]
    if nodest:
        F.append(finding("DB14", "Medium", f"{len(nodest)} redirect(s) without a target URL.", [r["url_from"] for r in nodest[:L]]))

    # ------------------------------------------------------------ pages
    vcols = db.columns("ir_ui_view")
    # 17-19: '' / NULL = everyone; 20: 'public' = everyone
    vis = "nullif(nullif(v.visibility, ''), 'public')" if "visibility" in vcols else "null"
    url_is_json = db.q("select data_type from information_schema.columns where table_name='website_page' and column_name='url'")
    url_is_json = bool(url_is_json and url_is_json[0]["data_type"] == "jsonb")
    lang0 = next(iter(deflang.values()), "en_US")
    url_sql = f"coalesce(p.url->>'{lang0}', p.url->>'en_US')" if url_is_json else "p.url"
    pages = db.q(f"select p.id, {url_sql} as url, {'p.url' if url_is_json else 'null'} as url_translations, p.website_id, p.is_published, p.website_indexed, {vis} as visibility, v.key, "
                 f"v.website_meta_title as mt, v.website_meta_description as md, v.website_meta_og_img as og, v.name "
                 f"from website_page p join ir_ui_view v on v.id=p.view_id "
                 f"where p.website_id is null or p.website_id in ({wl_sql}) order by p.url")
    def tval(js, wid):
        if not js:
            return None
        lang = deflang.get(wid) or next(iter(deflang.values()), "en_US")
        return (js.get(lang) or js.get("en_US") or "").strip() or None
    pub = [p for p in pages if p["is_published"]]
    noidx = [p for p in pub if not p["website_indexed"]]
    restricted = [p for p in pub if p["visibility"]]
    miss_title = [p for p in pub if p["website_indexed"] and not p["visibility"] and not tval(p["mt"], p["website_id"])]
    miss_desc = [p for p in pub if p["website_indexed"] and not p["visibility"] and not tval(p["md"], p["website_id"])]
    translated_urls = sum(1 for p in pages if isinstance(p.get("url_translations"), dict) and len(set(p["url_translations"].values())) > 1)
    out["facts"]["pages"] = {"url_translatable": url_is_json, "pages_with_translated_urls": translated_urls, "total": len(pages), "published": len(pub), "published_noindex": len(noidx),
                             "published_restricted": len(restricted), "missing_meta_title": len(miss_title),
                             "missing_meta_description": len(miss_desc)}
    if noidx:
        F.append(finding("DB20", "Info", f"{len(noidx)} published page(s) are set to not indexed (meta noindex, left out of the sitemap). Check each is intended.",
                         [p["url"] for p in noidx[:L]], fix="Website > Site > Pages: 'Indexed' toggle, or Page Properties > Indexed."))
    if miss_desc:
        F.append(finding("DB21", "Medium", f"{len(miss_desc)} published, indexed page(s) have no meta description in the default language.",
                         [p["url"] for p in miss_desc[:L]], fix="Open the page > Site > Optimize SEO."))
    if miss_title:
        F.append(finding("DB22", "Low", f"{len(miss_title)} published, indexed page(s) have no custom meta title (Odoo then uses '<page name> | <website name>').",
                         [p["url"] for p in miss_title[:L]]))
    urlcount = Counter((p["website_id"], p["url"]) for p in pages)
    dupurl = [k for k, c in urlcount.items() if c > 1]
    if dupurl:
        F.append(finding("DB23", "Medium", f"{len(dupurl)} URL(s) belong to several website.page records (generic + website-specific copies).",
                         [{"website": k[0], "url": k[1]} for k in dupurl[:L]]))

    # ------------------------------------------------------------ COW views
    cow = db.q(f"select v.key, v.website_id, v.write_date from ir_ui_view v where v.website_id in ({wl_sql}) and v.key is not null "
               f"and v.key not like 'website.page%%' and exists (select 1 from ir_ui_view g where g.key=v.key and g.website_id is null) order by v.key")
    out["facts"]["website_specific_view_copies"] = len(cow)
    layout_cow = [c for c in cow if c["key"] in ("website.layout", "web.frontend_layout", "website.footer_custom", "website.template_header_default")]
    if cow:
        F.append(finding("DB30", "Medium" if layout_cow else "Low",
                         f"{len(cow)} standard view(s) have a website-specific copy (made when someone edited them in the website builder). Module updates no longer reach these copies, so SEO fixes shipped in a template (head, product page) may not show.",
                         [c["key"] for c in cow[:L]],
                         fix="Settings > Technical > Views (debug mode): compare each copy with the module view; archive/delete the copy (on staging first) when it holds no needed builder edit."))

    # ------------------------------------------------------------ products
    if db.has("product_template", "is_published"):
        lang_any = next(iter(deflang.values()), "en_US")
        pcols = db.columns("product_template")
        desc_cols = [c for c in ("description_ecommerce", "website_description", "description_sale") if c in pcols]
        desc_expr = " or ".join(f"(pt.{c} is not null and length(coalesce(pt.{c}::text,'')) > 20)" for c in desc_cols) or "false"
        wsite = "pt.website_id" if "website_id" in pcols else "null"
        prods = db.q(f"select pt.id, {tr('pt.name', lang_any)} as name, {wsite} as website_id, "
                     f"{tr('pt.website_meta_description', lang_any)} is null as no_meta_desc, "
                     f"{tr('pt.website_meta_title', lang_any)} is null as no_meta_title, "
                     f"not ({desc_expr}) as no_description, "
                     f"not exists (select 1 from ir_attachment a where a.res_model='product.template' and a.res_id=pt.id and a.res_field='image_1920') as no_image "
                     f"from product_template pt where pt.is_published and pt.active and ({wsite} is null or {wsite} in ({wl_sql}))")
        n = len(prods)
        out["facts"]["products"] = {"published": n, "no_meta_description": sum(p["no_meta_desc"] for p in prods),
                                    "no_meta_title": sum(p["no_meta_title"] for p in prods),
                                    "no_description": sum(p["no_description"] for p in prods),
                                    "no_image": sum(p["no_image"] for p in prods)}
        if n:
            nd = [p["name"] for p in prods if p["no_meta_desc"]]
            if nd:
                F.append(finding("DB40", "Medium" if len(nd) / n > 0.3 else "Low",
                                 f"{len(nd)}/{n} published products have no meta description (Odoo then falls back to the sales description or nothing).",
                                 nd[:L], fix="Product form > Website tab / editor 'Optimize SEO', or import website_meta_description in bulk."))
            nodesc = [p["name"] for p in prods if p["no_description"]]
            if nodesc:
                F.append(finding("DB41", "Medium" if len(nodesc) / n > 0.3 else "Low", f"{len(nodesc)}/{n} published products have no ecommerce/website/sales description: thin product pages.", nodesc[:L]))
            noimg = [p["name"] for p in prods if p["no_image"]]
            if noimg:
                F.append(finding("DB42", "Medium", f"{len(noimg)} published products have no main image (no image in Product markup, weak listings).", noimg[:L]))
            names = Counter((p["name"] or "").strip().lower() for p in prods)
            dn = [k for k, c in names.items() if c > 1 and k]
            if dn:
                F.append(finding("DB43", "Low", f"{len(dn)} product name(s) are used by several published products: near-duplicate titles and slugs.", dn[:L]))
    if db.has("product_public_category"):
        lang_any = next(iter(deflang.values()), "en_US")
        cats = db.q(f"select c.id, {tr('c.name', lang_any)} as name, {tr('c.website_meta_description', lang_any)} is null as no_meta "
                    f"from product_public_category c")
        out["facts"]["shop_categories"] = {"total": len(cats), "no_meta_description": sum(c["no_meta"] for c in cats)}
        if cats and sum(c["no_meta"] for c in cats):
            F.append(finding("DB44", "Low", f"{sum(c['no_meta'] for c in cats)}/{len(cats)} eCommerce categories have no meta description.",
                             [c["name"] for c in cats if c["no_meta"]][:L]))

    # ------------------------------------------------------------ blog
    if db.has("blog_post"):
        lang_any = next(iter(deflang.values()), "en_US")
        bcols = db.columns("blog_post")
        idx = "bp.website_indexed" if "website_indexed" in bcols else "true"
        posts = db.q(f"select bp.id, {tr('bp.name', lang_any)} as name, {idx} as indexed, "
                     f"{tr('bp.website_meta_description', lang_any)} is null as no_meta, "
                     f"{tr('bp.subtitle', lang_any) if 'subtitle' in bcols else 'null'} is null as no_subtitle, "
                     f"bp.author_id is null as no_author "
                     f"from blog_post bp where bp.is_published")
        out["facts"]["blog_posts"] = {"published": len(posts), "no_meta_description": sum(p["no_meta"] for p in posts),
                                      "no_author": sum(p["no_author"] for p in posts)}
        if posts and sum(p["no_meta"] for p in posts):
            F.append(finding("DB50", "Low", f"{sum(p['no_meta'] for p in posts)}/{len(posts)} published blog posts have no meta description (Odoo falls back to the teaser).",
                             [p["name"] for p in posts if p["no_meta"]][:L]))
        if posts and sum(p["no_author"] for p in posts):
            F.append(finding("DB51", "Low", f"{sum(p['no_author'] for p in posts)} published blog posts have no author (weak E-E-A-T signal).",
                             [p["name"] for p in posts if p["no_author"]][:L]))

    # ------------------------------------------------------------ menus
    if db.has("website_menu"):
        menus = db.q(f"select m.id, m.website_id, m.page_id from website_menu m where m.website_id in ({wl_sql}) and m.page_id is not null")
        by_id = {p["id"]: p for p in pages}
        bad = [by_id[mn["page_id"]]["url"] for mn in menus if mn["page_id"] in by_id and not by_id[mn["page_id"]]["is_published"]]
        if bad:
            F.append(finding("DB60", "Medium", f"{len(bad)} menu link(s) point to unpublished pages (visitors and crawlers get a 404).", bad[:L]))

    order = ["Critical", "High", "Medium", "Low", "Info"]
    F.sort(key=lambda f: order.index(f["severity"]))
    out["summary"] = {s: sum(1 for f in F if f["severity"] == s) for s in order}
    if major and major not in (17, 18, 19, 20):
        out["meta"]["warning"] = f"Odoo {major} is outside the verified 17-20 range."
    dump(out)


if __name__ == "__main__":
    main()
