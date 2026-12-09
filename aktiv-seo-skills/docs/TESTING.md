# How this pack was tested (2026-12-03)

## Environment
- Official `odoo/odoo` branches 17.0, 18.0, 19.0 and 20.0 (Community), each
  running locally with PostgreSQL 16, modules `website_sale` + `website_blog`
  with demo data, two languages (en_US default, fr_FR), two websites.
- Python 3.11 (Odoo 17) and 3.12 (18-20) for Odoo; Python 3.13 for the skills.
- Upstream claude-seo runtime set up with `scripts/aktiv-seo setup` (venv + Chromium).

## Final regression (installed into `<project>/.claude/skills/`)
| Version | verify_facts | live probe (C/H/M/L/I) | code scan, broken test module (C/H/M/L/I) | code scan, Odoo's own website modules: High | DB probe (C/H/M/L/I) |
|---|---|---|---|---|---|
| 17 | 25/25 ok | 0/1/5/1/3 | 0/2/6/7/4 | 0 | 0/2/2/4/3 |
| 18 | 25/25 ok | 0/1/5/1/3 | 0/4/6/7/4 | 0 | 0/2/2/4/3 |
| 19 | 25/25 ok | 0/1/5/1/4 | 0/7/7/7/1 | 0 | 0/2/2/4/3 |
| 20 | 25/25 ok | 0/1/2/2/4 | 0/10/7/7/1 | 0 | 0/2/2/4/3 |

The remaining live High on each version is `db-manager-public` (the test
servers run with `list_db` on); the database Highs are DB01 (test websites
have no Domain).

## Scenarios checked
- **Domain mismatch** (Odoo 18, Domain set to another host): probe reported
  Critical `robots-disallow-all` and `key-page-noindex`, High
  `robots-sitemap-other-host` and `canonical-other-host` (role production).
- **Base URL wrong** (`web.base.url` = localhost:8069): `canonical-other-host`
  on every page, DB01 High.
- **hreflang** with 2 languages: reciprocity, self-reference and x-default
  verified on all four versions; `/en` -> `/` answers 303 on all four.
- **Product markup**: microdata on 17/18, JSON-LD Product/ProductGroup on 19,
  `@graph` with BreadcrumbList on 20; `/shop/<category>/<product>` 200 with
  category-free canonical on 19, 301 on 20; `/shop/product/<slug>` 301 on all.
- **Lazy LCP image**: main product image `loading="lazy"` on all four.
- **Drift**: before/after diff on Odoo 20 after a Domain change and a custom
  robots.txt: 16 regressions reported, exit code 1.
- **Read-only DB**: a write in the probe's session settings is rejected
  (`cannot execute UPDATE in a read-only transaction`); the probe refuses to
  run without `--staging-confirmed`.

## Fix patterns installed and verified on live pages
| Pattern | 17 | 18 | 19 | 20 |
|---|---|---|---|---|
| lcp-image (`ir.qweb._post_processing_att`) -> `loading="eager" fetchpriority="high"` | ok | ok | ok | ok |
| sitemap-function (version-aware Domain/slug) -> URLs listed | ok | ok | ok | ok |
| robots-allow (`_get_allowed_robots_routes`) | ok (2nd group at end) | ok (2nd group at end) | ok (top) | ok (top) |
| product-markup-17-18 (microdata sku, url, availability with website_sale_stock) | ok | ok | - | - |
| product-markup-19 (`_to_markup_data`) | - | - | ok | - |
| product-markup-20 (`_prepare_jsonld_vals`) | - | - | - | ok |

## Not tested
- Odoo Enterprise source (not available): Enterprise paths are scanned as
  context at run time only.
- Real public production sites, CDNs and reverse proxies.
- Paid APIs (Google, DataForSEO, Moz): the scripts are upstream and untouched.
- Patterns marked "syntax-checked" in fix-patterns.md (seo-metadata on a new
  model, llms-17-19).
