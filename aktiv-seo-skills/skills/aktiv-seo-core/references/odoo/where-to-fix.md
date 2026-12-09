# Where to fix SEO items in Odoo 17-20

Two kinds of fix: **settings/content** (done by a website editor in the
backend or the website builder, no code) and **code** (a custom module, see
`fix-patterns.md`). Prefer the setting when one exists. Menu paths below were
checked in the 17.0 and 20.0 sources; 18/19 use the same labels unless noted.
"Debug mode" = activate developer mode (Settings > Activate the developer mode,
or add `?debug=1` to a backend URL).

| Item | No-code fix (where) | Code fix |
|------|---------------------|----------|
| Website Domain (canonical/hreflang/sitemap host, robots `Disallow: /` on mismatch) | Website > Configuration > Settings > **Domain** (`https://www.example.com`, one per website) | Never hard-code `web.base.url` in data files |
| `web.base.url` drifting to a staging/login host | Settings > Technical > System Parameters (debug mode): `web.base.url`, add `web.base.url.freeze` = `True` on production | - |
| robots.txt extra rules | Website > Configuration > Settings > **Edit robots.txt** (appended after Odoo's block) | `_get_allowed_robots_routes()` override on the `Home`/`Website` controller for `Allow:` lines |
| llms.txt (20 only) | Website > Configuration > Settings > **Edit llms.txt** | 17-19: a module route `/llms.txt` with `sitemap=False` |
| Sitemap content | Page **Indexed** toggle and Published state (Website > Site > Pages, or Page Properties in the builder) | `sitemap=` function on the route (`fix-patterns.md#sitemap-function`) |
| Sitemap refresh | Wait 12 h, or delete the cached attachments `/sitemap-<website_id>-*.xml` (Settings > Technical > Attachments, debug mode) | - |
| Meta title / description / keywords / social image of a page or record | Open it on the website > **Site > Optimize SEO** (`menu_optimize_seo`); also the "SEO" fields on products, categories, blogs, posts, events, jobs, courses | Model must inherit `website.seo.metadata` and pass `main_object` (`fix-patterns.md#seo-metadata`) |
| Page noindex | Page Properties > **Indexed** off (`website_indexed`) | - |
| Translated meta / slug | Switch language in the builder, then Optimize SEO (meta and `seo_name` are translatable; 20 also translates page URLs) | - |
| Redirects (301/302/308/404) | Website > Configuration > **Redirects** (debug mode needed on 17-19) | `website.rewrite` records in data; `request.redirect(url, code=301)` in controllers |
| Languages and default language | Website > Configuration > Settings > **Languages** / Default language | - |
| Hreflang | Automatic once 2+ languages are active on the website | Do not add hreflang tags by hand |
| Default social image | Website > Configuration > Settings > **Default Social Share Image** | - |
| Google Search Console verification | Website > Configuration > Settings > Google Search Console (code) or upload the `google<16 chars>.html` file (Odoo serves `/google<key>.html`) | - |
| Custom `<head>` code (analytics, verification tags) | Website > Configuration > Websites > open the website > **Custom Code** fields (`custom_code_head`, `custom_code_footer`); also the builder's code-injection dialog | Never add canonical/robots/hreflang/Product JSON-LD there |
| CDN | Website > Configuration > Settings > Content Delivery Network | - |
| Cookie bar / third-party blocking (18+) | Website > Configuration > Settings > Cookies Bar, Block third-party domains | - |
| `/website/info` exposure | Archive views `website.website_info` / `website.show_website_info` (Settings > Technical > Views, debug mode) | - |
| Database manager exposure | Server config `list_db = False`; block `/web/database/*` at the proxy | - |
| Product structured data | Fill product fields (internal reference = sku, barcode = gtin in 20, description, images); turn on reviews for ratings | `fix-patterns.md#product-markup` |
| LCP image lazy-loaded | - | `fix-patterns.md#lcp-image` |
| Image alt text | Builder: select image > Description (alt). Products: product name is used as alt | `alt` on `<img>` in templates |
| Website-specific view copies hiding module updates | Settings > Technical > User Interface > Views (debug mode): filter on the website, compare the copy with the module view, then archive/delete the copy so the module version applies again (on staging first: builder edits made on that view are lost). The builder's HTML / CSS Editor cannot reset views. | - |
| Restricted / password pages | Page Properties > Visibility | - |

## Product page URLs
- Use `product.website_url` in templates and links. `/shop/product/<slug>`
  costs a 301 hop (all versions). 19 also answers `/shop/<category>/<product>`
  with a canonical without the category; 20 redirects it (301).
- Renaming a product changes its slug; the old slug still resolves (same id)
  and redirects with 301.

## When the fix is a module change
Follow the user's module layout and version: put changes in their own custom
module (never edit Odoo Community/Enterprise files), add the version-correct
code from `fix-patterns.md`, bump the module version, upgrade it on staging
(`-u module`), then re-run the relevant probe to verify.
