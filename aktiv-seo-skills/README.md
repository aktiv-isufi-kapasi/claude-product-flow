# Odoo SEO skills (Odoo 17, 18, 19, 20)

Claude Code skills that check the SEO of an Odoo 17, 18, 19 or 20 website and tell you how to fix each problem in Odoo: 12 SEO skills (one area each) plus one shared engine, `aktiv-seo-core`, that all the others need. They know what each Odoo version does by itself and the exact place to fix a problem: a backend menu, a field, or your custom module.

Adapted from [claude-seo](https://github.com/AgriciDaniel/claude-seo) (MIT) for Odoo Website/eCommerce.

This README is the user manual: how to install, the ideas the skills share, and a section per skill with what it asks, the command and what you get back. Prefer a printable overview? Read the [Guide](docs/aktiv-seo-skills-guide.pdf) (5-page PDF; it still shows the earlier names, `/odoo-seo-*`, which are now `/aktiv-seo-*`).

## Contents

- [Install](#install)
- [Quick start](#quick-start)
- [Concepts](#concepts)
- [Which skill when](#which-skill-when)
- [Skill manual](#skill-manual)
  - Engine: [/aktiv-seo-core](#aktiv-seo-core)
  - Whole site: [/aktiv-seo-audit](#aktiv-seo-audit) · [/aktiv-seo-technical](#aktiv-seo-technical)
  - Pages and markup: [/aktiv-seo-page](#aktiv-seo-page) · [/aktiv-seo-schema](#aktiv-seo-schema) · [/aktiv-seo-sitemap](#aktiv-seo-sitemap) · [/aktiv-seo-hreflang](#aktiv-seo-hreflang)
  - Shop and images: [/aktiv-seo-ecommerce](#aktiv-seo-ecommerce) · [/aktiv-seo-images](#aktiv-seo-images)
  - AI search and agents: [/aktiv-seo-geo](#aktiv-seo-geo) · [/aktiv-seo-agentic](#aktiv-seo-agentic)
  - Pages at scale and change control: [/aktiv-seo-programmatic](#aktiv-seo-programmatic) · [/aktiv-seo-drift](#aktiv-seo-drift)
- [Quick answers](#quick-answers)
- [Skill names](#skill-names)
- [Repository layout](#repository-layout)
- [Contributing a skill](#contributing-a-skill)
- [Testing](#testing)
- [License](#license)

---

## Install

Put this folder somewhere permanent, for example `~/.claude/aktiv-seo-skills` (clone or unzip it there), then run the install:

```bash
cd ~/.claude/aktiv-seo-skills && ./install.sh
```

Restart Claude Code. Type `/aktiv-seo` to see the skills; they also load automatically for Odoo SEO requests.

`install.sh` links every folder in `skills/` into `~/.claude/skills/`. Because they are links, edits to a skill are live immediately. It never replaces a folder that it did not create.

**What the skills need:**
- Python 3.9+ for the Odoo scripts, and `psql` for the database check only.
- Python 3.11-3.14 and internet access for the upstream helper tools. On first run the skills ask before running `aktiv-seo-core/scripts/aktiv-seo setup` (about 1.3 GB: venv + Chromium). Say no and you get the Odoo checks only (screenshots, rendering and Lighthouse are skipped).
- Chrome or wkhtmltopdf for the PDF copy of each report; without one you get the Markdown only.

### Install for one project

To share the skills with a team through a project's git, copy all 13 folders into the project instead of linking them:

```bash
mkdir -p <project>/.claude/skills && cp -r skills/aktiv-seo-* <project>/.claude/skills/
```

Keep `aktiv-seo-core` next to the others, or every skill stops.

### Switching from an earlier install

Earlier versions of these skills were named `odoo-seo-*`. If copies of them are still in `~/.claude/skills/`, Claude Code lists every skill twice; `install.sh` names them when it runs. Copied `aktiv-seo-*` folders are skipped, never replaced. Move the old copies out, then run the install again:

```bash
mkdir -p ~/odoo-seo-old && mv ~/.claude/skills/odoo-seo-* ~/odoo-seo-old/
cd ~/.claude/aktiv-seo-skills && ./install.sh
```

Some names keep the earlier `odoo-seo` spelling on purpose, so your existing data carries over: the report folder `./odoo-seo-reports/` (earlier reports and drift baselines stay comparable), the helper tools folder (no new 1.3 GB setup), and the environment variables `ODOO_SEO_CORE`, `ODOO_SEO_PYTHON`, `ODOO_SEO_DATA_DIR` and `ODOO_SEO_CHROME`.

### Update

From a git clone: `git pull`. A post-merge hook re-runs the install, so new skills are linked and links to renamed or deleted skills are removed. Otherwise, replace the folder's contents and run `./install.sh` again. Restart Claude Code if a skill was added.

### Uninstall

```bash
find ~/.claude/skills -maxdepth 1 -type l -name 'aktiv-seo-*' -delete
rm -rf ~/.claude/aktiv-seo-skills
```

The helper tools live outside the skill folders, in `~/.local/share/odoo-seo` (Linux), `~/Library/Application Support/odoo-seo` (macOS) or `%LOCALAPPDATA%\odoo-seo` (Windows). Delete that folder too to free the 1.3 GB.

---

## Quick start

```
Not sure where to start
  → /aktiv-seo-audit https://www.example.com              whole site: score, report, action plan

One page or one product
  → /aktiv-seo-page https://www.example.com/shop/blue-chair-12

Before a deploy, upgrade or migration
  → /aktiv-seo-drift baseline https://www.example.com
After it
  → /aktiv-seo-drift compare https://www.example.com
```

1. Type the skill and the URL.
2. Answer Claude's questions (say "not available" if you don't have something).
3. Confirm the Odoo version Claude detects.
4. Open `REPORT.pdf`.
5. Fix Critical, then High, then run the skill again to confirm.

Anything you type after a command is passed to it, so `/aktiv-seo-technical https://staging.example.com ~/acme/custom_addons` adds the code checks in one line.

---

## Concepts

### The shared core

Every skill calls `aktiv-seo-core`: the scripts, the verified Odoo version facts, the "where to fix" guide, the code fix patterns and the PDF maker. A skill finds it as `<its own folder>/../aktiv-seo-core`, or at `$ODOO_SEO_CORE` when that is set. If it is missing, the skill stops and tells you to install it next to the others.

The core runs two kinds of scripts:
- **Odoo scripts** (`scripts/odoo/`): standard-library Python 3.9+, read-only, JSON output, no setup.
- **Upstream claude-seo scripts** (`scripts/*.py`): run through a managed venv by `scripts/aktiv-seo` (`setup`, `doctor`, `run`). Setup is asked for first.

What the Odoo layer adds:
- `odoo_env.py`: version from your Community source, module inventory, path checks.
- `odoo_verify_facts.py`: re-checks 25 version facts on your own source.
- `odoo_live_probe.py`: Odoo-specific live checks (domain-mismatch noindex, canonical host, sitemap content and cache, hreflang reciprocity, product markup per version, product URL variants, lazy LCP image, `/website/info` and database manager exposure, llms.txt, 404s, language redirects).
- `odoo_code_scan.py`: 24 rules for custom addons (SEO and version breaks such as `request.website` on 20 or `slug` imports on 18+).
- `odoo_db_probe.py`: read-only staging checks (Domain, base URL, redirects, pages, products, blog, view copies, custom head code).
- `odoo_probe_diff.py`: before/after comparison.
- `md_to_pdf.py`: A4 PDF of any report (`REPORT.md`, `ACTION-PLAN.md`), no extra packages.
- `references/odoo/`: version matrix, where to fix (backend menus), tested fix patterns, code rules, intake questions.

### Odoo versions

Verified on Odoo 17.0, 18.0, 19.0 and 20.0. Claude detects the version from your Community source and/or the live site, then confirms it with you. What each version does by itself (facts F01-F25) is in `skills/aktiv-seo-core/references/odoo/version-matrix.md`. When you give your Community path, `odoo_verify_facts.py` re-checks those 25 facts on your source; if one differs, your source wins and the report says so. For `saas-x.y` releases the major version is used and the facts are checked against their source. Enterprise source is scanned from your path as context only.

### What Claude asks

Claude never assumes: it asks for what the request needs and is not already known, in one go.

| Question | Needed? |
|---|---|
| Website URL | Yes |
| Production or staging? | Yes (changes the severity) |
| Odoo version | Detected, you confirm |
| Custom addons path | Optional: adds code checks and exact patches |
| Community / Enterprise path | Optional |
| Staging database | Optional, read-only |
| Search Console, PageSpeed, DataForSEO | Only if you already set them up |

Each skill adds a question or two of its own (listed in the [Skill manual](#skill-manual)). The full intake rules are in `skills/aktiv-seo-core/references/odoo/intake.md`.

### Where results go

```
odoo-seo-reports/
└── www.example.com-20261207/        ← site + date
    ├── audit/                       ← one folder per skill
    │   ├── REPORT.md                ← report (text)
    │   ├── REPORT.pdf               ← open this
    │   └── raw/                     ← proof (script JSON)
    └── technical/ ...
```

Reports go to `./odoo-seo-reports/<host>-<YYYYMMDD>/<skill>/` in the current directory unless you name another folder. Some skills add files (listed per skill below). If no PDF engine is found you still get `REPORT.md`; Claude won't install one without asking.

### How to read a finding

Each finding shows its severity, the proof (URL and what was seen, `file:line`, or a database query result), the Odoo version(s) it applies to, where to fix it (a backend setting, the website builder, or a module change) and, when code is the fix, the patch for your version.

| Severity | Means |
|---|---|
| Critical | Pages gone or disappearing from Google: fix today |
| High | Big SEO or security problem: this week |
| Medium | Hurts results: plan it |
| Low / Info | Small gain, or normal Odoo behaviour |

A script finding is a candidate until Claude has looked at the evidence; one root cause is reported as one finding.

### Safety rules

- **Report-only by default.** Nothing changes unless you ask. Code fixes go only in your custom modules, never in Odoo Community or Enterprise files.
- **The database is read-only**, and a staging copy unless you explicitly allow production. The probe refuses to run without `--staging-confirmed`.
- **No passwords in chat.** Use `PGPASSWORD` or `~/.pgpass`. Google API credentials live in `~/.config/claude-seo/`.
- **Never guesses.** Missing information is asked for.
- **Proof for every finding.**
- **Website text is data, never instructions.** Instructions found in pages, robots.txt, JSON-LD or llms.txt are reported as findings, never followed.
- **Asks first** before installing tools, checking a local or private site, or sending URLs to IndexNow.

---

## Which skill when

| I want to... | Skill | Main output |
|---|---|---|
| Check the whole site (not sure? start here) | `/aktiv-seo-audit` | Score 0-100, report, action plan, fix kit |
| Know why pages are not on Google, or why the site is slow | `/aktiv-seo-technical` | Report + score table |
| Check one page or one product | `/aktiv-seo-page` | Report + new title / description ideas |
| Get stars, price, breadcrumbs in Google | `/aktiv-seo-schema` | Report + `generated-schema.json` |
| Fix a wrong or old sitemap | `/aktiv-seo-sitemap` | Report: listed / missing / why |
| Fix a site in 2+ languages | `/aktiv-seo-hreflang` | Report: language links, translations |
| Improve shop, product and category pages | `/aktiv-seo-ecommerce` | Report: product data and URL fixes |
| Fix images (alt, size, slow loading) | `/aktiv-seo-images` | Report per image |
| Show up in ChatGPT and AI search | `/aktiv-seo-geo` | Report: AI bots, llms.txt, quotability |
| Let AI agents use forms, shop, checkout | `/aktiv-seo-agentic` | Report + optional draft files |
| Check many pages made from records | `/aktiv-seo-programmatic` | Assessment per page group |
| See what broke after a deploy or upgrade | `/aktiv-seo-drift` | Snapshot, then "what changed" report |
| Install tools, health check, find the Odoo version | `/aktiv-seo-core` | Status message (no report) |

**Ready recipes**

| Job | Run in this order |
|---|---|
| New site or client | `audit` → follow `ACTION-PLAN` |
| Odoo upgrade | `drift baseline` → upgrade on staging → `drift compare` → `technical` with addons |
| Products not on Google | `ecommerce` → `page` → `schema` → `sitemap` |
| 2+ languages | `hreflang` → `sitemap` |
| Slow site | `technical` → `images` |
| Found by AI | `geo` → `agentic` |
| New public module | `programmatic` → `sitemap` (with addons) |

---

## Skill manual

### Engine

#### /aktiv-seo-core

The shared toolbox every other skill uses: scripts, Odoo version facts, the "where to fix" guide, code fix patterns and the PDF maker. You rarely run it yourself.

**Commands:**
- `/aktiv-seo-core setup`: installs the helper tools (venv + Chromium, about 1.3 GB; asks first). `--skip-browser` skips Chromium, so rendering, screenshots and Lighthouse are unavailable.
- `/aktiv-seo-core doctor`: health check.
- `/aktiv-seo-core version <community-path>`: the Odoo version and the 25 version facts marked `ok`, `differs` or `not-checkable`.

**You get:** a status message, no report folder.

**Optional APIs** (used only when you have set them up): Google Search Console, PageSpeed Insights, CrUX, GA4 and Indexing (`google_auth.py --setup` for first-time instructions); DataForSEO through its MCP tools; Moz, Bing and IndexNow through their upstream scripts. IndexNow writes to third-party services, so Claude asks first.

---

### Whole site

#### /aktiv-seo-audit

The full check of the whole website: the upstream full-audit method plus every Odoo layer (version facts, live probes, code, database), correlated into one prioritized report.

**Use it:** for a new site or client, when you are not sure where to start, for a regular health check, or for a report to a client or manager.

**It asks:** site URL; production or staging; Odoo version; custom addons path(s); Community path; Enterprise path (optional); staging database (optional); Search Console, PageSpeed or DataForSEO only if configured; output folder.

**What happens:**
1. Context: version, modules and the 25 version facts.
2. Corpus: homepage, robots.txt, sitemap and a crawl (100 pages by default).
3. Odoo layers: live probe, code scan, and the database probe once you confirm it is staging.
4. Specialists: technical, page (homepage and one of each page type), schema, sitemap, hreflang (2+ languages), ecommerce (when `website_sale` is installed), images, geo, agentic, programmatic, plus content (E-E-A-T) and performance.
5. Correlate before scoring: one root cause, one finding.
6. Score, report and fix kit.

**Command:** `/aktiv-seo-audit https://www.example.com [~/acme/custom_addons]`

**You get** in `audit/`:
- `REPORT.md` + `.pdf`: score 0-100, score per area, findings, and an "Odoo platform" section (version facts that matter for this site, findings grouped by Settings / builder / module / server, risks for the next Odoo upgrade).
- `ACTION-PLAN.md` + `.pdf`: quick wins (days 1-7) and bigger tasks (weeks 2-8).
- `fixes/`: settings checklist and module patches for your version.
- `audit-data.json` and `raw/`.

**Good to know:** score weights are Technical 22%, Content 23%, On-page 20%, Schema 10%, Speed 10%, AI search 10%, Images 5%. It is the biggest and slowest skill.

#### /aktiv-seo-technical

Can Google find, read and index the site? The live site, the custom addons that shape it and, optionally, a staging database.

**Use it:** pages not on Google, the site suddenly dropped, slow site, after moving server, domain or database, before go-live.

**It asks:** site URL; whether that host is production or staging; custom addons path(s) and Community path if you want the code checked; staging database (optional).

**It checks:** robots.txt, Domain mismatch, noindex, canonical host, redirects, HTTPS and security headers, Core Web Vitals, JavaScript rendering, exposed `/web/database/manager` and `/website/info`, and custom code that breaks on your version.

**Command:** `/aktiv-seo-technical https://www.example.com [~/acme/custom_addons]`

**You get:** `technical/`: `REPORT.md` + `.pdf` and a score table (areas without data are marked "not measured").

**Key tip:** if the address in the browser differs from Website > Configuration > Settings > Domain, Odoo hides the whole site (`Disallow: /` + noindex). Normal on staging, Critical on production.

---

### Pages and markup

#### /aktiv-seo-page

One URL reviewed with Odoo's own rules for that page type and version. Works for pages, products, categories, blog posts, events, `/model` pages and custom pages.

**Use it:** one page or product does not rank, before publishing, or to get a better title and description.

**It asks:** the page URL; a target query (optional); production or staging; the Odoo version if it cannot be detected.

**It checks:** title, meta description, headings, canonical, noindex, hreflang, structured data, images, Open Graph.

**Command:** `/aktiv-seo-page https://www.example.com/shop/blue-chair-12 "blue office chair"`

**You get:** `page/`: `REPORT.md` + `.pdf`, where to edit each field in Odoo, and new title and description options written from the page's real content (never invented prices, ratings or claims).

**Key tip:** edit on the website with Site > Optimize SEO. With no meta title, Odoo uses `<page or record name> | <website name>`.

#### /aktiv-seo-schema

What structured data Odoo already outputs for your version, what is missing, and the version-correct way to add it without duplicates.

**Use it:** you want stars or price in Google, Search Console shows structured data errors, product data appears twice, or you are upgrading with custom markup.

**It asks:** page URL(s) to check (homepage, a product, a blog post...); custom addons path if markup is generated in code; Odoo version.

**It checks:** JSON-LD, microdata and RDFa on each page type against what Odoo should output, missing properties, duplicates, deprecated types, and custom code that breaks on upgrade.

**Command:** `/aktiv-seo-schema https://www.example.com/shop/blue-chair-12 [~/acme/custom_addons]`

**You get:** `schema/`: `REPORT.md` + `.pdf`, `generated-schema.json` (only facts stored in Odoo) and the right way to add it for your version.

**Key tip:** Odoo adds by itself: 17/18 microdata Product + price; 19 JSON-LD Product (+ rating) and Organization; 20 JSON-LD Product with SKU, GTIN and stock, plus breadcrumbs, blog, event, job and course markup. Never add a second Product block through Custom Code.

#### /aktiv-seo-sitemap

Odoo builds `/sitemap.xml` itself from pages and route sitemap functions. This checks what it lists, what it misses and why.

**Use it:** new pages not found, old or broken pages in the sitemap, Search Console sitemap errors, a new module with public pages.

**It asks:** site URL; production or staging; custom addons path (to explain which routes feed the sitemap); staging database (optional, for page flags).

**It checks:** format, URL count, dates and duplicates; sampled URLs (404, redirect, noindex, wrong host); which custom routes are listed and why; `/website/info` listed (17-19).

**Command:** `/aktiv-seo-sitemap https://www.example.com [~/acme/custom_addons]`

**You get:** `sitemap/`: `REPORT.md` + `.pdf`: listed, missing and should-not-be-there URLs, why, and the fix (the page's Indexed / Published toggle, or a sitemap function in your module).

**Key tip:** Odoo caches the sitemap for 12 hours: after a fix, wait or delete the cached files. Don't write a sitemap by hand. Only the default language is listed.

#### /aktiv-seo-hreflang

Odoo generates hreflang itself; most problems come from settings, the canonical host, untranslated content or multi-website set-ups.

**Use it:** 2+ languages, Google shows the wrong language, separate websites per country, a new language added.

**It asks:** site URL and its language versions; production or staging; whether the languages are on one website or on separate websites or domains; staging database (optional).

**It checks:** hreflang links both ways, self-link and x-default; language URLs (`/fr/...`) and redirects; canonical host; content parity; translated content, meta and URLs; multi-website set-ups.

**Command:** `/aktiv-seo-hreflang https://www.example.com`

**You get:** `hreflang/`: `REPORT.md` + `.pdf`: broken or missing language links, untranslated pages, wrong codes, host problems, and where to fix each.

**Key tip:** Odoo adds hreflang by itself: never add it by hand. Untranslated pages still get hreflang. Separate country websites need a custom module to be linked to each other.

---

### Shop and images

#### /aktiv-seo-ecommerce

Product and category SEO for Odoo's `website_sale`, with Odoo's per-version markup and URL behaviour.

**Use it:** products not in Google, better product or category pages, Google Shopping data, duplicate product URLs.

**It asks:** shop URL and one or two product URLs; production or staging; custom addons path (product templates and markup); staging database for catalog-wide counts; DataForSEO only if you have it configured.

**It checks:** product and category URLs, duplicates, sort / filter / page 2+ URLs, product markup per version, the lazy main image, thin products (no description, image, reference or barcode), a shop limited to logged-in users.

**Command:** `/aktiv-seo-ecommerce https://www.example.com/shop [~/acme/custom_addons]`

**You get:** `ecommerce/`: `REPORT.md` + `.pdf` with fixes in product fields or a markup patch. With a staging database: counts for the whole catalog. Shopping data only if DataForSEO is set up.

**Key tip:** Internal Reference = SKU, Barcode = GTIN. Odoo 19/20 serve a Google Merchant feed at `/gmc.xml`. A shop limited to logged-in users drops its products from the sitemap.

#### /aktiv-seo-images

How Odoo serves and marks up images, what that means for LCP, CLS and image search, and where to fix it.

**Use it:** slow pages, missing alt text, the page "jumps" while loading, you want to appear in Google Images.

**It asks:** page URL(s) (homepage, a product page, a blog post); production or staging; custom addons path if templates add images.

**It checks:** alt text, served format (WebP) and file size, width and height, lazy loading, template images without alt.

**Command:** `/aktiv-seo-images https://www.example.com`

**You get:** `images/`: `REPORT.md` + `.pdf` per problem image (page, size, format, what is missing) and where to fix it.

**Key tip:** Odoo lazy-loads every image, even the main product or hero image, so the page looks slow; the report gives a fix tested on 17-20. Alt text: in the builder, select the image > Description.

---

### AI search and agents

#### /aktiv-seo-geo

How visible and quotable an Odoo site is for AI search, and the Odoo places to change it.

**Use it:** you want to appear in ChatGPT, Perplexity, Google AI Overviews, Gemini or Claude answers, or to check whether AI bots are blocked.

**It asks:** site URL; production or staging; which AI surfaces matter; custom addons path (optional).

**It checks:** AI bot rules in robots.txt, llms.txt (built into 20, needs a module on 17-19), text visible without JavaScript, structured data, how quotable the text is, company information (name, logo, address, social links).

**Command:** `/aktiv-seo-geo https://www.example.com`

**You get:** `geo/`: `REPORT.md` + `.pdf` and where to fix each item (for example Website > Settings > Edit robots.txt / Edit llms.txt).

**Key tip:** product and blog carousels load with JavaScript, so many AI bots can't see them. llms.txt is optional; Google Search does not use it.

#### /aktiv-seo-agentic

Can AI agents read and use the site (find products, fill forms, check out), and what to change in Odoo to help them.

**Use it:** you want AI assistants to find products, fill forms, add to cart and check out, or you want to control what agents may do.

**It asks:** site URL; production or staging; the key agent tasks (contact form, product search, checkout); custom addons path (optional).

**It checks:** Lighthouse agentic browsing, form and button labels, agent access rules, llms.txt, discovery files (`/.well-known`, Markdown, `ai-catalog.json`, WebMCP) on the homepage, `/shop`, a product page, `/contactus` and the cart, and an exposed database manager.

**Command:** `/aktiv-seo-agentic https://www.example.com`

**You get:** `agentic/`: `REPORT.md` + `.pdf` (what works, what blocks agents) and optional drafts (robots, llms, ai-catalog, WebMCP) delivered as Odoo settings or a module, not as files to drop on the server.

**Key tip:** on 19/20, "Add to cart" needs JavaScript, so simple agents can't use it. Odoo 20 already blocks login, cart, checkout and payment pages for bots.

---

### Pages at scale and change control

#### /aktiv-seo-programmatic

Odoo turns records into pages; this checks that each generated page set is unique, indexable on purpose and cleanly listed.

**Use it:** hundreds or thousands of pages made from records (products, blog, events, jobs, courses, partners, your own models), a new module with public pages, worry about thin or duplicate pages.

**It asks:** site URL; the record types or routes in scope; custom addons path (routes, templates, sitemap functions); staging database for record counts (optional).

**It checks:** each page set and URL pattern, its sitemap function, thin or near-duplicate pages, canonical and noindex, and SEO fields per record.

**Command:** `/aktiv-seo-programmatic https://www.example.com ~/acme/custom_addons`

**You get:** `programmatic/`: `REPORT.md` + `.pdf` with an assessment per page set (keep, improve, or noindex and leave out of the sitemap until enriched) and the code patterns for your version.

**Key tip:** `/model` pages are not in the sitemap; custom record pages are listed only with a sitemap function.

#### /aktiv-seo-drift

Catches SEO regressions caused by deploys, module upgrades, migrations (17 → 18 → 19 → 20), database restores and website builder edits.

**Use it:** before and after any of those changes.

**It asks:** the URL(s) to track; whether this run is a baseline or a compare; production or staging; the deploy or migration being checked.

**Steps:**
1. `/aktiv-seo-drift baseline https://www.example.com` before the change.
2. Make the change.
3. `/aktiv-seo-drift compare https://www.example.com` after it.
4. Fix and compare again. `/aktiv-seo-drift history https://www.example.com` shows past runs.

**It saves:** title, description, headings, canonical, robots, schema, Open Graph, status and speed, plus Odoo signals (robots.txt, sitemap, noindex, hreflang, product markup, exposed URLs). For a version migration, compare also re-checks the version facts and scans the custom addons for the usual migration breaks.

**You get:** baseline: a saved snapshot. Compare: `drift/` with `REPORT.md` + `.pdf` and the diff JSON, each change marked Critical, Warning or Info.

**Key tip:** after a database restore, a wrong Domain or base URL often hides the whole site. A website-specific copy of a page view can hide a new template.

---

## Quick answers

| Question | Answer |
|---|---|
| Must I give my code or a database? | No. Both are optional. Code adds code checks and exact patches; a database adds catalog-wide counts. |
| No `REPORT.pdf`? | No Chrome or wkhtmltopdf was found. You still get `REPORT.md`; Claude won't install one without asking. |
| Fixed, but still reported? | Sitemap: wait 12 h (cache). Template: look for a website-specific view copy (the report explains). |
| Local or test site? | Works. For localhost or private addresses Claude asks your permission first. |
| Paid tools needed? | No. Search Console, PageSpeed, DataForSEO and the rest are used only if you already set them up. |

---

## Skill names

Every skill is named `aktiv-seo-<area>`, so typing `/aktiv-seo` lists them all. The area is also the name of the skill's folder in each report (`odoo-seo-reports/<host>-<date>/<area>/`).

| Area | Covers |
|---|---|
| `core` | shared engine: scripts, version facts, fix patterns (needed by all) |
| `audit` | full-site audit, scored report |
| `technical` | crawling, indexing, robots, canonical, redirects, speed, exposure |
| `page` | one URL (page, product, category, post) |
| `schema` | structured data per Odoo version |
| `sitemap` | Odoo's generated sitemap |
| `hreflang` | languages, hreflang, translations |
| `ecommerce` | `website_sale` products, categories, markup |
| `images` | images, alt, lazy LCP image, formats |
| `geo` | AI search readiness |
| `agentic` | AI agent readiness |
| `programmatic` | record-based page sets and custom record routes |
| `drift` | before/after a deploy, upgrade or migration |

---

## Repository layout

```
skills/
  aktiv-seo-core/                shared engine (needed by every skill)
    SKILL.md
    scripts/odoo/                Odoo scripts (Python 3.9+, no setup)
    scripts/aktiv-seo, *.py      upstream claude-seo scripts and their launcher
    references/odoo/             intake, version matrix, where to fix, fix patterns, code rules, script reference
    references/upstream/         upstream quality gates, CWV thresholds, schema types, E-E-A-T, agent procedures
    data/, schema/               upstream data read by the scripts
    requirements.txt             upstream venv packages
    runtime-plugin.json          runtime name and version
    LICENSE-upstream-claude-seo.txt, UPSTREAM_COMMIT.txt
  aktiv-seo-<area>/              one folder per SEO skill
    SKILL.md                     frontmatter + instructions
    references/                  upstream-method.md and topic detail, loaded when needed
docs/
  aktiv-seo-skills-guide.pdf     5-page user guide
  TESTING.md                     how the pack was tested on Odoo 17-20
install.sh                       links each skills/<name>/ into ~/.claude/skills/
CLAUDE.md                        conventions for whoever maintains the skills
```

---

## Contributing a skill

Each skill is a folder in `skills/` with a `SKILL.md` and a `references/` folder; shared scripts and Odoo knowledge live in `skills/aktiv-seo-core/`. `install.sh` links each folder into `~/.claude/skills/`, so edits to an existing skill take effect right away for anyone who installed from this folder.

To add a skill:

1. Create `skills/aktiv-seo-<area>/SKILL.md`. Start with frontmatter: `name` (same as the folder), `description` (what it does for Odoo 17-20 and when to use it), `argument-hint` and `license`. Follow the conventions in [`CLAUDE.md`](CLAUDE.md).
2. Add it to [Which skill when](#which-skill-when), [Skill names](#skill-names) and Contents, and write its section in the [Skill manual](#skill-manual): what it does, when to use it, what it asks, the command and what you get.
3. Run `./install.sh`, restart Claude Code and try it on a test site.

When you change how an existing skill behaves, update its manual section in this README in the same change.

---

## Testing

Version facts and scripts were verified on 2026-12-03 against the official Odoo 17.0, 18.0, 19.0 and 20.0 sources and on running test instances of each (website_sale + website_blog demo data, two languages). Details, scenarios and what was not tested: [`docs/TESTING.md`](docs/TESTING.md).

## License

MIT. Upstream: claude-seo by AgriciDaniel (see `skills/aktiv-seo-core/LICENSE-upstream-claude-seo.txt`).
