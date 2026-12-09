# Odoo 17 / 18 / 19 / 20: SEO behaviour that differs by version

Verified on 2026-12-03 against the official `odoo/odoo` branches 17.0, 18.0,
19.0 and 20.0 (file paths below are relative to the Community root), and
checked live on test databases of each version with eCommerce and blog demo data.
A project can run a patched fork or a saas-* release: re-check with
`scripts/odoo/odoo_verify_facts.py --community <path>` (facts F01-F25) before
relying on a line here. Never state a fact for a version it was not verified for.

## Quick table

| # | Behaviour | 17 | 18 | 19 | 20 | Where |
|---|-----------|----|----|----|----|-------|
| F01 | robots.txt says `Disallow: /` (and every page gets `meta robots noindex`) when the request host differs from Website > Domain | yes | yes | yes | yes | `website/views/website_templates.xml` template `robots`; `website.layout` head; `website._is_indexable_url()` |
| F02 | robots.txt disallows `/web/login`, `/web/signup`, `/web/reset_password`, `/my/` by default, and modules add rules (website_sale: `/shop/cart`, `/shop/checkout`, `/shop/payment`, `/shop/confirmation`; website_blog: `/blog/*/feed`) | no | no | no | yes | template `robots`, block `robots_module_rules` |
| F03 | `/llms.txt` route (content in Settings > "Edit llms.txt", field `website.llms_txt`; 404 when empty) | no | no | no | yes | `website/controllers/main.py` |
| F04 | Sitemap cached as `ir.attachment` `/sitemap-<website>-<hash>.xml` for 12 h | yes | yes | yes | yes | `SITEMAP_CACHE_TIME` |
| F05 | 45,000 URLs per sitemap file, then a sitemap index | yes | yes | yes | yes | `LOC_PER_SITEMAP` |
| F06 | Listing pages 2+ (`pager` page != 1) get `meta robots noindex` | no | no | yes | yes | `website.layout` `no_index` |
| F07 | canonical (and hreflang) output only for public visitors | yes | no (always) | no | no | `website.layout` |
| F08 | `hreflang` set incl. `x-default`, only on the canonical URL and when the website has 2+ languages | yes | yes | yes | yes | `website.layout` (17: `website._get_alternate_languages`) |
| F09 | QWeb adds `loading="lazy"` to every `<img>` that has no `loading` attribute, including the image widget (product main image) | yes | yes | yes | yes | `website/models/ir_qweb.py` `_post_processing_att` |
| F10 | Module-level `slug()`, `unslug()`, `url_for()`, `slugify()` importable from `http_routing.models.ir_http` | yes | no | no | no | 18+: `env['ir.http']._slug()`, `._unslug()`, `._url_for()`, `._slugify()` |
| F11 | `request.website` exists | yes | yes | yes | no | 20: `self.env.website` / `request.env.website` |
| F12 | `env.website` property | no | no | no | yes | `odoo/orm/environments.py` |
| F13 | `@route(type='json')` is a deprecated alias of `'jsonrpc'` | n/a | n/a | yes | yes | `odoo/http.py` (19), `odoo/http/routing_map.py` (20) |
| F14 | Product page structured data is microdata (`itemtype="http://schema.org/Product"`, Offer with price + priceCurrency only) | yes | yes | no | no | `website_sale/views/templates.xml` |
| F15 | Product JSON-LD built by `product._to_markup_data(website)` (Product / ProductGroup with hasVariant, AggregateRating when reviews on) | no | no | yes | no | `website_sale/models/product_*.py` |
| F16 | JSON-LD through `website.structured_data.mixin` (`_prepare_jsonld_vals`, `_get_jsonld_dict`, `_render_jsonld`) as one `@graph` with BreadcrumbList | no | no | no | yes | `website/models/mixins.py` |
| F17 | Offer `availability` (InStock/OutOfStock) in product markup | no | no | no | yes (storable variants) | `website_sale/models/product_product.py` |
| F18 | `/shop/<category>/<product>` answers 200 and its canonical drops the category | n/a | n/a | yes | n/a | `website_sale/models/website.py` `_get_canonical_url` |
| F19 | Non-canonical product paths (`/shop/<category>/<product>`, `/shop/product/<product>`) 301 to `product.website_url` | no | no | no | yes | `website_sale/controllers/main.py` `product()` |
| F20 | `/website/info` (lists installed apps) listed in the sitemap when its views are active | yes | yes | yes | no (sitemap=False, noindex,nofollow) | `website/controllers/main.py` |
| F21 | `website.page.url` is translatable (one URL per language; DB column is jsonb) | no | no | no | yes | `website/models/website_page.py` |
| F22 | Website > Configuration > Redirects menu needs debug mode | yes | yes | yes | no | `website/views/website_rewrite.xml` |
| F23 | `request.redirect()` default code is 303 | yes | yes | yes | yes | `odoo/http.py` / `odoo/http/requestlib.py` |
| F24 | website_sale adds an Organization JSON-LD block to every page | no | no | yes | no (website does it) | `website_sale/views/templates.xml` |
| F25 | `website.layout` outputs `structured_data or website._render_jsonld()` (Organization at least) on every page | no | no | no | yes | `website/views/website_templates.xml` |

## Details per area

### Domain, canonical and base URL (all versions)
- Canonical, hreflang, Open Graph `og:url` and the sitemap `Sitemap:` line are
  built from `website.get_base_url()`: the Website **Domain** field, else the
  system parameter `web.base.url`. `web.base.url` is rewritten when an admin
  logs in on another host unless `web.base.url.freeze` is set.
- `website._is_indexable_url(url_root)` compares the request host with the
  Domain (ignoring `www.` and http/https). When they differ: robots.txt is
  `Disallow: /` + a `Sitemap:` line on the Domain, and every page has
  `<meta name="robots" content="noindex">`. Correct on a staging copy, fatal
  when the production Domain is wrong.
- 17: `website._get_canonical_url(canonical_params)`; query string only from
  `canonical_params` (e.g. events `date=old`). 18: no `_get_canonical_url`;
  the layout calls `url_localized(lang_code=lang, canonical_domain=...)`.
  19/20: `website._get_canonical_url()` (no arguments), path only, query string
  dropped; homepage canonical is always `/`.
- `/shop?order=...`, `/shop?attrib=...`, `?search=` canonicalise to the path
  without the query (all versions; verified live with `?order=`).

### robots.txt
- Served by the `website` module from template `website.robots`; the custom
  text from Settings > "Edit robots.txt" (`website.robots_txt`) is appended
  after a `# custom #` banner, inside the opening `User-agent: *` group.
- `_get_allowed_robots_routes()` (web `Home` controller) lets modules add
  `Allow:` lines. 17/18 append them as a second `User-agent: *` group at the
  very end; 19/20 put them at the top of the first group.
- 20 adds Disallow for login/signup/reset-password and `/my/`, and lets modules
  add rules through `robots_module_rules` (F02; website_blog opens a second
  `User-agent: *` group for its feed rule, which crawlers merge).
- Verified live: 17/18 put `_get_allowed_robots_routes()` Allow lines in a
  second `User-agent: *` group after the custom block; 19/20 at the top.

### Sitemap
- Includes: published, indexed (`website_indexed`), non-restricted
  `website.page` records (17-19: visibility empty; 20: `visibility='public'`),
  plus every route with a `sitemap=` function or an enumerable public website
  route without `sitemap=False`. A public `website=True` GET route with no
  `sitemap` key logs "No Sitemap value provided" and is listed when it has no
  required argument. 20 also warns when `sitemap=True` and the endpoint redirects.
- Sitemap functions run in the website's default language: translated URLs
  are not listed (hreflang in each page head covers them).
- `lastmod` from the page's `write_date` (19/20: the later of the page and
  its view `write_date`); `priority` from the view priority when != 16. No
  `changefreq`. Controller URLs get `lastmod` only if their sitemap function
  yields one.
- `sitemap_qs2dom()` returns a list (17/18) or a `Domain` (19/20).
- 20: `_enumerate_pages(..., ignore_custom_homepage=True)`: a custom
  homepage URL is not listed twice.
- To refresh before the 12 h expire: delete the cached attachments
  (`ir.attachment` with url like `/sitemap-<website_id>-%`), or wait.

### Pagination and listing pages
- `/shop/page/N`, `/blog/page/N`, `/event/page/N`: canonical is the page URL
  itself (all versions). 19/20 add `noindex` on page 2+ (F06). Products on deep
  pages stay discoverable through the sitemap and category pages.

### hreflang
- Only when the website has 2+ languages, the page is on its canonical URL and
  (17) the visitor is public. Values: language code alone when only one region
  of that language is active (`fr`), else `fr-be` style; `es_419` special-cased
  (18+). `x-default` = default language URL.
- Default language has no URL prefix. `/en/...` for the default language
  redirects to the unprefixed URL with **303** (`redirect_query` default, all
  versions); a language alias (`/fr_FR/...`) redirects with 301. Bots are not
  redirected by browser language (`auto_redirect_lang` skips them).

### Structured data
- 17/18: microdata only (Product, Offer price + priceCurrency, name, image,
  url, description). No JSON-LD in website/website_sale (website_forum 18 has
  QAPage JSON-LD).
- 19: JSON-LD `Organization` on every page (website_sale) and `Product` /
  `ProductGroup` (`hasVariant`) on product pages; aggregateRating when the
  reviews option is active; no availability. Limit of variants via system
  parameter `website_sale.markup_data_limit_variants`.
- 20: one `@graph` per page: website `Organization` fallback on every page,
  Product/ProductGroup (sku, gtin, additionalProperty, availability for
  storable variants), BreadcrumbList, CollectionPage on /shop, BlogPosting,
  Event, JobPosting, Course/LearningResource, QAPage/DiscussionForumPosting.
- Extend with: 17/18 QWeb microdata (`fix-patterns.md#product-markup-17-18`);
  19 `_to_markup_data`; 20 `_prepare_jsonld_vals` / `_get_jsonld_dict`.

### Images
- Image fields are served as `/web/image/<model>/<id>/<field>[/<size>]/<name>?unique=<hash>`
  (`image_1920`, `image_1024`, `image_512`, `image_256`, `image_128`).
  20 adds `srcset` to the image widget.
- The editor stores resized WebP versions of uploaded images (web_editor in
  17, html_editor 18+); product images keep their uploaded format.
- F09 makes every QWeb image lazy, including the hero/product image (LCP).
  Fix: `fix-patterns.md#lcp-image` (tested on 17-20).

### URLs and redirects
- Product URL: `/shop/<slug>-<id>` (`product.website_url`). Legacy
  `/shop/product/<slug>` 301s in all versions. 19 adds `/shop/<category>/<product>`
  (200 with category-free canonical); 20 301s it (F18, F19).
- Records are addressed by `<slug>-<id>`: a wrong slug with the right id
  301-redirects to the current slug (renaming a product keeps old links working).
- Unknown product or page: 404 (verified live).
- `website.rewrite` types: 301, 302, 308 (the controller is served on url_to
  and url_from answers a 308 redirect to it), 404 (route disabled). Menu needs debug mode on 17-19 (F22).
- `request.redirect(url)` defaults to 303: pass `code=301` for permanent moves.

### Pages and SEO fields
- `website.seo.metadata` fields on pages, products, categories, blogs, posts,
  events...: `website_meta_title`, `website_meta_description`,
  `website_meta_keywords`, `website_meta_og_img`, `seo_name` (translatable,
  jsonb in the DB). For `website.page` they live on the page's `ir.ui.view`.
- Page flags: `is_published`, `website_indexed` (False = meta noindex + out of
  the sitemap), visibility (restricted pages are left out of the sitemap).
- Editing a standard view in the website builder creates a website-specific
  copy (`ir.ui.view` with `website_id`); module updates no longer change it.

### Custom code API changes that break SEO features
| Change | 17 | 18 | 19 | 20 |
|--------|----|----|----|----|
| slug helpers | `from odoo.addons.http_routing.models.ir_http import slug` | `env['ir.http']._slug(rec)` | same as 18 | same as 18 |
| current website | `request.website` | `request.website` | `request.website` | `self.env.website` |
| get_request_website() | yes | yes | yes | removed |
| website.get_current_website() | yes | yes | yes | removed (`env.website`) |
| canonical helper | `_get_canonical_url(canonical_params)` | none (`_url_localized`) | `_get_canonical_url()` | `_get_canonical_url()` |
| hreflang helper | `_get_alternate_languages()` | removed | removed | removed |
| product markup hook | QWeb microdata | QWeb microdata | `_to_markup_data(website)` | `_prepare_jsonld_vals(**kw)` / `_get_jsonld_dict()` |
| JSON route type | `json` | `json` | `jsonrpc` (`json` deprecated) | `jsonrpc` |
| Domain helper | lists | lists | `from odoo.fields import Domain` | same |
| website_sale templates folder | `views/` | `views/` | `views/` | `templates/` (ids unchanged) |
| Backend URL | `/web` | `/odoo` (+ `/web`) | `/odoo` | `/odoo` |
