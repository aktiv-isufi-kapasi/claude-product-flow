# Odoo scripts (scripts/odoo/)

Seven scripts, standard-library Python 3.9+, each printing JSON (shared
helpers in `odoo_common.py`). They only read the site, the source or the
database; the one exception is `md_to_pdf.py`, which writes PDF copies of
reports. Run them with `python3 "<CORE>/scripts/odoo/<script>.py" ...` (no
runtime setup needed). `<CORE>` is the absolute path of the `aktiv-seo-core`
skill folder.

## odoo_env.py: version and module inventory
```
python3 <CORE>/scripts/odoo/odoo_env.py --community <odoo-src> --addons <custom1> [--addons <custom2>] [--enterprise <ent>]
```
Returns `version` (major/minor/source), path checks, custom modules (website
related, routes, themes) and `warnings` (missing paths, manifest majors that
differ from Community, Enterprise of another version). Without `--community`
the version is inferred from manifests and must be confirmed with the user.

## odoo_verify_facts.py: re-check version facts on the user's source
```
python3 <CORE>/scripts/odoo/odoo_verify_facts.py --community <odoo-src> [--version 18]
```
25 facts (F01-F25 in version-matrix.md); status `ok`, `differs` or
`not-checkable`. When a fact `differs`, trust the user's source and say so.

## odoo_live_probe.py: Odoo-specific live checks
```
python3 <CORE>/scripts/odoo/odoo_live_probe.py <url> [--version 17-20] [--site-role production|staging|unknown]
        [--checks detect,robots,sitemap,head,products,lazy,exposure,llms,errors,urls] [--pages /path ...]
        [--sample 10] [--no-rpc] [--insecure]
```
Requests: GET/HEAD only, plus one JSON-RPC call to
`/web/webclient/version_info` (public, read-only; skip with `--no-rpc`).
`--insecure` only for a self-signed staging certificate.

| Check | What it does | Finding ids |
|-------|--------------|-------------|
| detect | homepage, generator meta, server version (HTML session info + RPC), languages from hreflang | home-unreachable, not-odoo, version-mismatch, version-unsupported, version-disclosed |
| robots | Odoo template, domain-mismatch `Disallow: /`, Sitemap line host, login disallows, AI crawler groups | robots-not-200, robots-disallow-all, robots-no-sitemap, robots-sitemap-other-host, robots-no-login-disallow, robots-content-type |
| sitemap | index/urlset, child files, hosts, lastmod/priority counts, kinds (products, categories, posts, /website/info), sample URLs: status, noindex, self-canonical | sitemap-not-200, sitemap-invalid-xml, sitemap-other-host, sitemap-website-info, sitemap-default-language-only, sitemap-url-not-200, sitemap-url-noindex, sitemap-url-not-canonical |
| head | `/`, `/shop`, `/shop?order=`, `/shop/page/2`, `/blog`, `/contactus` + `--pages`: canonical, robots, description, h1, og:image; hreflang reciprocity from the homepage | canonical-missing, canonical-duplicate, canonical-other-host, canonical-http, canonical-keeps-params, h1-count, meta-description-missing, key-page-noindex, pagination-noindex(-overridden), og-image-missing, hreflang-* |
| products | first product from the sitemap: microdata vs JSON-LD per version, Offer availability, duplicates, `/shop/product/<slug>`, `/shop/<category>/<product>` (19/20), unknown product 404 | product-no-markup, product-microdata-only, product-no-jsonld, product-no-breadcrumb-jsonld, product-duplicate-jsonld, product-no-offer, offer-no-availability, product-image-relative, product-microdata-and-jsonld, legacy-product-url-*, category-product-url-self-canonical, missing-product-soft-404 |
| lazy | homepage + product page: first image inside `#wrap`/`<main>` lazy-loaded, missing alt, missing dimensions | lcp-candidate-lazy, images-missing-alt |
| exposure | `/website/info`, `/web/database/manager`, `/web/database/selector`, `/web/login`, `/odoo`, `/web` | website-info-public, db-manager-public |
| llms | `/llms.txt` (route exists only in 20) | llms-empty-odoo20 |
| errors | random URL status | soft-404, 404-redirects |
| urls | `//shop`, `/shop/`, default-language prefix | default-lang-prefix-200, default-lang-prefix-303 |

Repeated findings are merged: `count` and up to 10 `examples`.
Severity of `robots-disallow-all` depends on `--site-role` (Critical on
production, Info on staging, High when unknown).

## odoo_code_scan.py: custom code rules OC01-OC24
```
python3 <CORE>/scripts/odoo/odoo_code_scan.py --version <17-20> --addons <custom> [--addons ...] [--enterprise <ent>] [--rules OC01,OC11]
```
See code-rules.md. Output also lists the public HTTP routes found (`routes`),
useful for sitemap and programmatic reviews.

## odoo_db_probe.py: read-only database checks
```
PGPASSWORD=... python3 <CORE>/scripts/odoo/odoo_db_probe.py --db <name> [--host h] [--port p] [--user u] [--website-id N] --staging-confirmed
```
Uses `psql` with `default_transaction_read_only=on` and a 60 s statement
timeout; refuses without `--staging-confirmed`.

| Id | Meaning |
|----|---------|
| DB00 | website module not installed |
| DB01 | website without Domain (canonical/hreflang from web.base.url; High when it looks like localhost/staging) |
| DB02 | Domain without https:// |
| DB03 | Custom `<head>` code contains canonical / robots / JSON-LD / hreflang / noindex |
| DB04 | custom robots.txt has `Disallow: /` |
| DB05 | custom robots.txt opens its own `User-agent: *` |
| DB06 | browser-language redirect active (info; bots not redirected) |
| DB07 | CDN on without URL |
| DB08 | llms.txt empty (20) |
| DB10-DB14 | redirects: 302s, chains, loops, duplicates, missing target |
| DB20-DB23 | pages: published but noindex, missing meta description/title, duplicate URLs |
| DB30 | website-specific copies of standard views (block module updates) |
| DB40-DB44 | products and categories: missing meta description, missing description, missing image, duplicate names, categories without meta |
| DB50-DB51 | blog posts: missing meta description, missing author |
| DB60 | menu entries pointing to unpublished pages |

Facts include installed website modules, websites (domain, languages,
robots/custom code sizes, CDN, cookie bar), config parameters
(`web.base.url`, freeze), redirect counts, page/product/blog counts.

## odoo_probe_diff.py: before/after comparison
```
python3 <CORE>/scripts/odoo/odoo_probe_diff.py <before.json> <after.json>
```
Compares two `odoo_live_probe.py` outputs taken with the same arguments
(before and after a deploy, module upgrade or migration). Returns
`regressions`, `improvements`, `changes` and a `summary` with their counts.
Regressions: new findings above Info, a finding whose severity got worse,
`Disallow: /` added to robots.txt, sitemap status no longer 200 or more than
10% of its URLs gone, and probed pages whose status leaves 200, that gain
noindex, or lose their canonical, JSON-LD types or hreflang. Exit code 1 when
there is at least one regression, else 0 (`aktiv-seo-drift` relies on it).

## md_to_pdf.py: PDF copy of a report
```
python3 <CORE>/scripts/odoo/md_to_pdf.py <REPORT.md | report folder> [-o out.pdf]
        [--engine auto|chrome|wkhtmltopdf] [--paper A4|Letter] [--keep-html]
```
Writes `<name>.pdf` next to each input; a folder converts every `REPORT.md`
and `ACTION-PLAN.md` below it (`raw/` skipped). Standard library only: Markdown
is converted in-script and printed by a local headless Chrome/Chromium
(`$ODOO_SEO_CHROME`, PATH, macOS app, Playwright's Chromium), else by
wkhtmltopdf. Raw HTML in the Markdown is escaped, and scripts and remote loads
are blocked while printing. Prints one JSON line per file (`output`, `engine`,
`pages`, or `error`). Headings starting with Critical/High/Medium/Low/Info and
table cells that are exactly pass/warn/fail or a severity are colour-coded.

## Upstream scripts (scripts/*.py)
The 70 claude-seo scripts (page checks, rendering, crawl, sitemap discovery,
schema, drift, PageSpeed/CrUX/GSC, DataForSEO, Lighthouse agentic, ...) run
through the managed runtime:
```
<CORE>/scripts/aktiv-seo setup          # once: creates the venv (+ Chromium)
<CORE>/scripts/aktiv-seo doctor --json   # readiness
<CORE>/scripts/aktiv-seo run <script>.py <args>
```
Python 3.11-3.14 is required for these (override with `ODOO_SEO_PYTHON`).
The venv lives in `~/.local/share/odoo-seo` (Linux), `~/Library/Application
Support/odoo-seo` (macOS) or `%LOCALAPPDATA%\odoo-seo` (Windows); override with
`ODOO_SEO_DATA_DIR`. They refuse localhost/private hosts unless the user sets
`CLAUDE_SEO_LOCAL_TARGETS=host:port`, and a loopback proxy unless
`CLAUDE_SEO_TRUSTED_PROXIES` is set (see upstream SECURITY rules in each
skill's `references/upstream-method.md`).
