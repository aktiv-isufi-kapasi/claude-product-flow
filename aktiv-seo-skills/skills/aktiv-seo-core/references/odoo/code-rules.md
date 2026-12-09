# Code rules OC01-OC24 (scripts/odoo/odoo_code_scan.py)

The scanner reads Python with `ast` and XML with line-aware patterns. It flags
candidates; you confirm each one by opening the file before reporting it.
Code guarded by `release.version_info` checks (multi-version modules) is still
flagged: say so instead of reporting it as broken. Enterprise paths are
scanned as context and their severities are capped at Info (the user cannot
edit them).

| Id | Versions | Default severity | What | Fix |
|----|----------|------------------|------|-----|
| OC01 | 20 | High | `request.website` (AttributeError in 20) | `self.env.website` / `request.env.website` |
| OC02 | 18-20 | High | `from odoo.addons.http_routing.models.ir_http import slug/unslug/url_for/slugify` (removed in 18: ImportError, the module fails to load) | `env['ir.http']._slug()`, `._unslug()`, `._url_for()`, `._slugify()` |
| OC03 | 19-20 | Low | `@route(type='json')` deprecated | `type='jsonrpc'` |
| OC04 | all | Medium | public `website=True` GET route without `sitemap=` (warning, auto-listing when the route has no required args) | `sitemap=False` or a sitemap function |
| OC05 | all | Medium | `sitemap=True` on a route that redirects (redirecting URLs in the sitemap; 20 logs it) | sitemap function yielding final URLs |
| OC06 | all | Low/Info | `request.redirect()` without `code=` (303) or with 302/303/307 in a public page route | `code=301` for permanent moves; keep 303 for form/actions |
| OC07 | all | Medium | public HTML route rendering a template without `website=True` | add `website=True` |
| OC08 | 18-20 | High | `_get_canonical_url` used with the wrong signature (absent in 18; no arguments in 19/20) | see version-matrix "canonical helper" |
| OC09 | 18-20 | High/Medium | `_get_alternate_languages` (removed after 17) | rely on website.layout hreflang |
| OC10 | all | Medium | template rendered by a public website route never reaches `website.layout` (no canonical/meta/hreflang/OG) | wrap in `t-call="website.layout"` |
| OC11 | all | High/Medium | template adds canonical / hreflang / meta robots / meta description to `<head>` (xpath into the layout head), or canonical / hreflang / meta description inside `<t t-set="head">` | pass values to website.layout; never duplicate |
| OC12 | all | High when it duplicates Odoo's own markup (19: Product/ProductGroup/Organization; 20: Organization, Product, BreadcrumbList, BlogPosting, Event, JobPosting, Course, QAPage), else Info | hard-coded `application/ld+json` | extend `_to_markup_data` (19) / `_prepare_jsonld_vals` (20) |
| OC13 | all (High on 19/20, Low on 17/18) | xpath on `@itemprop`/`@itemscope` in a `website_sale.*` inheriting view (microdata removed in 19: the view fails on upgrade) | anchor on ids/classes/`t-field` |
| OC14 | all | High on 20, Info elsewhere | JSON-LD hook of another version (`_to_markup_data` only runs on 19; `_prepare_jsonld_vals`/`_get_jsonld_dict` only on 20) | use the hook of the running version |
| OC15 | 19-20 | Medium | `sitemap_qs2dom()` result added to a list (`+`, `+=`); it is a `Domain` in 19+ | `dom &= Domain(...)` |
| OC16 | all | Medium | `website.rewrite` data record with `302` | 301 / 308 |
| OC17 | all | Info | data file sets `website_indexed` False | confirm intent |
| OC18 | all | Low/Info | `<img>` without `alt`; static `<img>` without width/height | add alt, dimensions |
| OC19 | all | Low | hard-coded `localhost`, `127.0.0.1`, `:8069` URL | relative URLs / `website.get_base_url()` |
| OC20 | all | High | `web.base.url` set in a data file | website Domain |
| OC21 | all | Medium | public record route (`<model("x"):rec>`) on a custom model without `website.seo.metadata` | inherit the mixin, pass `main_object` |
| OC22 | all | Low | product URL built with `/shop/product/` (301 hop) | `product.website_url` |
| OC23 | all | Medium | custom `/robots.txt`, `/sitemap.xml` or `/llms.txt` route | compare with Odoo's behaviour for the version |
| OC24 | 20 | High | `get_request_website` (removed in 20) | `self.env.website` |

## Precision notes (measured on the Odoo source itself)
Scanning Odoo's own `website`, `website_sale`, `website_blog`,
`website_event`, `website_slides`, `website_forum` and `http_routing` gives
0 High findings on 17, 18, 19 and 20 (OC04/OC06/OC18 Low/Info remain, which
is expected for standard code). A deliberately broken test module triggers
every rule on the versions it applies to.
