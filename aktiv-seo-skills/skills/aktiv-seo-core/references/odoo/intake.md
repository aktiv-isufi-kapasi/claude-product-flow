# Intake: what to ask before an Odoo SEO run (do not assume)

Ask only what the current request needs and is not already known from the
conversation. Use the question tool when available (several questions in one
card), otherwise ask in plain text. Never guess a path, a version, a database
or whether a host is production.

## 1. The site
- **URL** of the site (and the language versions if it has several). Required
  for live checks.
- **Role of that host:** production, staging, or local. It changes severities
  (a `Disallow: /` is expected on staging, Critical on production).
- Local/private host (`localhost`, `192.168.x.x`, Tailscale): the upstream
  scripts refuse it unless the user agrees to `CLAUDE_SEO_LOCAL_TARGETS=host:port`.
  The Odoo scripts accept any host the user names.

## 2. Odoo version
- Detect: `odoo_env.py --community <path>` (from `odoo/release.py`) and/or the
  live probe (`detect`). Confirm with the user when the two disagree or when
  neither is available. Supported and verified: 17, 18, 19, 20. For saas-x.y
  releases, use the major and run `odoo_verify_facts.py` on their source.

## 3. Source paths (only when code is in scope)
Ask for each separately; any may be "not available":
- **Custom / project addons** path(s): one or more folders holding modules
  (folders with `__manifest__.py`). Required for the code scan.
- **Odoo Community** source root (folder with `odoo-bin` and `addons/`):
  used to detect the version and re-verify facts. Optional but recommended.
- **Odoo Enterprise** addons path: optional; scanned as context only.
Check each path exists and holds what it should (odoo_env.py warns) before
going on.

## 4. Database (optional, read-only)
- Only on a **staging/backup copy** unless the user explicitly allows
  read-only queries on production. Ask: database name, host, port, user.
  Password via `PGPASSWORD` or `~/.pgpass`, never in the command or chat.
- The probe refuses to run without `--staging-confirmed`.

## 5. Optional data
- Google Search Console / Bing exports, PageSpeed key (`PSI_API_KEY` or the
  upstream `google_auth.py` setup), DataForSEO/Moz credentials: used only when
  the user has configured them. Never ask for secrets in chat.

## 6. Output
- Reports go to `./odoo-seo-reports/<host>-<YYYYMMDD>/<skill>/` in the current
  working directory unless the user names another folder.
- Default mode is **report-only**: findings and suggested patches. Edit the
  user's code only when they ask, in their custom module, never in
  Community/Enterprise.

## Minimal intake per skill
| Skill | Needs |
|-------|-------|
| aktiv-seo-page | URL (+ target query optional) |
| aktiv-seo-technical, aktiv-seo-sitemap, aktiv-seo-hreflang, aktiv-seo-images, aktiv-seo-geo, aktiv-seo-agentic | URL, role; code paths optional |
| aktiv-seo-schema, aktiv-seo-ecommerce | URL (a product page for e-commerce); code paths optional |
| aktiv-seo-programmatic | URL and/or custom addons path |
| aktiv-seo-drift | URL(s), and whether this is a baseline or a compare run |
| aktiv-seo-audit | URL, role, code paths, database (each optional but asked) |
