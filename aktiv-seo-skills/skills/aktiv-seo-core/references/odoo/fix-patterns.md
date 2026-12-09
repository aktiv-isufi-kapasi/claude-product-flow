# Version-correct fix patterns (Odoo 17-20)

Rules: put changes in the user's own custom module (never in Odoo Community or
Enterprise files); write code for the version the project runs (detected,
then confirmed); propose patches in the report and change the user's code
only when they ask. After a change: upgrade the module on staging, clear the
sitemap cache if the sitemap is affected, and re-run the probe that found the
issue.

Tested = installed on Odoo 17, 18, 19 and 20 test databases with the eCommerce
demo data and checked on the live pages (2026-12-03). Each pattern says its status.

---------------------------------------------------------------------------
## lcp-image
**Problem:** Odoo adds `loading="lazy"` to every QWeb `<img>` without a
`loading` attribute, the image widget included (website `ir.qweb`
`_post_processing_att`, all versions). The main product image is then lazy.
**Fix (tested 17/18/19/20):**
```python
# models/ir_qweb.py
from odoo import models


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _post_processing_att(self, tagName, atts):
        if tagName == 'img' and 'loading' not in atts and 'product_detail_img' in (atts.get('class') or ''):
            atts['loading'] = 'eager'
            atts['fetchpriority'] = 'high'
        return super()._post_processing_att(tagName, atts)
```
`product_detail_img` is the class of the product page images in all four
versions (every image of the product carousel gets it, so a product with many
images loads them all eagerly; restrict further if that matters). For a hero
image in your own template, write the attributes directly:
`<img src="..." loading="eager" fetchpriority="high" width="1200" height="600" alt="..."/>`.

---------------------------------------------------------------------------
## product-markup
### product-markup-17-18 (microdata; tested 17 and 18)
```python
# models/product_template.py
from odoo import models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _seo_schema_availability(self):
        self.ensure_one()
        if not hasattr(self, '_is_sold_out'):      # website_sale_stock not installed
            return False
        return 'https://schema.org/OutOfStock' if self._is_sold_out() else 'https://schema.org/InStock'
```
```xml
<template id="product_microdata_extra" inherit_id="website_sale.product" name="SEO: product identifiers">
    <xpath expr="//h1[@itemprop='name']" position="after">
        <meta t-if="product.default_code" itemprop="sku" t-att-content="product.default_code"/>
        <meta t-if="product.barcode" itemprop="gtin" t-att-content="product.barcode"/>
    </xpath>
</template>
<template id="product_price_availability" inherit_id="website_sale.product_price" name="SEO: offer availability">
    <xpath expr="//*[@itemprop='offers']" position="inside">
        <t t-set="seo_availability" t-value="product._seo_schema_availability()"/>
        <link t-if="seo_availability" itemprop="availability" t-att-href="seo_availability"/>
        <link itemprop="url" t-att-href="website.get_base_url() + product.website_url"/>
    </xpath>
</template>
```
These xpaths use `itemprop` anchors that exist only in 17/18: drop this
module before upgrading to 19 (the views would fail to apply).

### product-markup-19 (JSON-LD via `_to_markup_data`; tested 19)
### product-markup-20 (JSON-LD via `_prepare_jsonld_vals`; tested 20)
```python
# models/product_product.py  (19 or 20: keep only the method for your version)
from odoo import models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _seo_jsonld_extra(self, vals):
        # Only facts stored in Odoo. Never invent brand, rating, shipping or return data.
        if self.default_code and 'sku' not in vals:
            vals['sku'] = self.default_code
        if self.barcode and 'gtin' not in vals:
            vals['gtin'] = self.barcode
        offer = vals.get('offers')
        if isinstance(offer, dict) and 'availability' not in offer and hasattr(self, '_is_sold_out'):
            offer['availability'] = ('https://schema.org/OutOfStock' if self._is_sold_out()
                                     else 'https://schema.org/InStock')
        return vals

    # Odoo 19
    def _to_markup_data(self, website):
        return self._seo_jsonld_extra(super()._to_markup_data(website))

    # Odoo 20
    def _prepare_jsonld_vals(self, **kwargs):
        return self._seo_jsonld_extra(super()._prepare_jsonld_vals(**kwargs))
```
On 19 `_is_sold_out` comes from `website_sale_stock`; on 20 it is in
`website_sale`. 20 already outputs sku, gtin and availability for storable
variants, so the helper only fills gaps. Brand, shipping (`shippingDetails`)
and returns (`hasMerchantReturnPolicy`) must come from real fields or
policies: add them only when the project stores them.

---------------------------------------------------------------------------
## sitemap-function (tested 17/18/19/20)
```python
from odoo import http, release
from odoo.http import request
from odoo.addons.website.models.ir_http import sitemap_qs2dom

MAJOR = release.version_info[0]          # or write only your version's branch
if MAJOR >= 19:
    from odoo.fields import Domain


def sitemap_brands(env, rule, qs):
    Category = env['product.public.category']
    dom = sitemap_qs2dom(qs, '/brands', Category._rec_name)   # list (17/18) / Domain (19/20)
    website = env.website if MAJOR >= 20 else env['website'].get_current_website()
    if MAJOR >= 19:
        dom &= Domain(website.website_domain())
    else:
        dom += website.website_domain()
    for cat in Category.search(dom):
        loc = '/brands/%s' % env['ir.http']._slug(cat)        # 17: from odoo.addons.http_routing.models.ir_http import slug; slug(cat)
        if not qs or qs.lower() in loc:
            yield {'loc': loc}


class Brands(http.Controller):
    @http.route(['/brands/<model("product.public.category"):category>'], type='http', auth='public',
                website=True, sitemap=sitemap_brands)
    def brand(self, category, **kw):
        return request.render('my_module.brand_page', {'main_object': category, 'category': category})

    @http.route('/brands-help', type='http', auth='public', website=True, sitemap=False)
    def brands_help(self, **kw):
        return request.redirect('/brands', code=301)
```
Yield only published, indexable, canonical URLs. Give utility routes
`sitemap=False`. Passing `main_object` makes Optimize SEO and the record's
meta fields apply to the page.

---------------------------------------------------------------------------
## seo-metadata (syntax-checked; same mixin in 17-20)
```python
class Brand(models.Model):
    _name = 'my.brand'
    _inherit = ['website.seo.metadata', 'website.published.multi.mixin']
    _description = 'Brand'
    name = fields.Char(required=True, translate=True)
```
Render record pages with `t-call="website.layout"` and pass
`main_object=record` so website.layout reads `website_meta_title`,
`website_meta_description` and `website_meta_og_img`, and `website_indexed`
when the model has it.

---------------------------------------------------------------------------
## version-api (syntax only)
| Need | 17 | 18 | 19 | 20 |
|------|----|----|----|----|
| slug of a record (Python) | `from odoo.addons.http_routing.models.ir_http import slug` then `slug(rec)` | `self.env['ir.http']._slug(rec)` | same | same |
| slug in QWeb | `slug(rec)` | `slug(rec)` | `slug(rec)` | `slug(rec)` |
| current website (controller/model) | `request.website` | `request.website` | `request.website` | `self.env.website` (`request.env.website`) |
| canonical URL | `website._get_canonical_url(canonical_params)` | `self.env['ir.http']._url_localized(lang_code=request.lang.code, canonical_domain=website.get_base_url())` | `website._get_canonical_url()` | `website._get_canonical_url()` |
| JSON route | `type='json'` | `type='json'` | `type='jsonrpc'` | `type='jsonrpc'` |
| permanent redirect | `request.redirect(url, code=301)` | same | same | same |

---------------------------------------------------------------------------
## robots-allow (syntax-checked)
```python
from odoo.addons.website.controllers.main import Website

class WebsiteSEO(Website):
    def _get_allowed_robots_routes(self):
        return super()._get_allowed_robots_routes() + ['/brands/']
```
For Disallow rules use Settings > Edit robots.txt rather than code.

---------------------------------------------------------------------------
## llms-17-19 (syntax-checked; Odoo 20 has this built in)
```python
class Llms(http.Controller):
    @http.route('/llms.txt', type='http', auth='public', website=True, multilang=False, sitemap=False)
    def llms_txt(self, **kw):
        text = request.website.sudo().x_llms_txt or ''   # a custom Text field on website
        if not text.strip():
            raise request.not_found()
        return request.make_response(text, headers=[('Content-Type', 'text/plain; charset=utf-8')])
```

---------------------------------------------------------------------------
## Things not to do
- Do not add `<link rel="canonical">`, `hreflang` or `meta robots` in templates
  or Custom Code: website.layout already outputs them (duplicates).
- Do not add Product/Organization JSON-LD on 19/20 next to Odoo's own: extend
  the hooks above.
- Do not set `web.base.url` in data files; set the website Domain.
- Do not disable Odoo's 19/20 noindex on listing pages 2+ without a reason;
  make sure products are reachable via categories and the sitemap instead.
