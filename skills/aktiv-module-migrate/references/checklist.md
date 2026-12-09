# Migration checklist

Go through every file of the module. For each item, compare against the target
version's source and the version table (`../../aktiv-project-dev/references/odoo-versions.md`).
Repeat for every series between source and target.

## Manifest (`__manifest__.py`)
- `version`: series part set to the target (`18.0.1.4.0` → `19.0.1.4.0`).
- `depends`: every module still exists in the target, under the same name.
- `data`, `demo`, `assets`: every listed file exists; asset bundle names still exist in the target.
- `license`, `installable`, `auto_install`: still valid keys and values.

## Python (`models/`, `wizard/`, `controllers/`, `report/`)
- Every `_inherit` / `_name` model exists in the target.
- Every field used from another model still exists, with the same type and name.
- Every overridden method still exists in the target, with the same signature and return value. A renamed or removed method means the override never runs: no error, just missing behaviour.
- Overrides call `super()` with the target's arguments.
- Decorators and APIs: check `api.*` decorators, `name_get` / `_compute_display_name`, `read_group` / `_read_group`, `fields.*` attributes, `_sql_constraints` / `models.Constraint`, `_rec_names_search`, against the target source.
- Removed models used directly (e.g. `product.packaging` from 19.0): plan the replacement.
- Controllers: route decorators, `type="json"` / `"jsonrpc"`, `auth`, and the request API used.

## Views and data (`views/`, `data/`, `report/`)
- List views: `<tree>` or `<list>` and `view_mode` per the version table.
- Visibility: `attrs` / `states` or `invisible="..."` / `readonly` / `required` expressions.
- Every `inherit_id` exists; every XPath still finds its target in the target version's parent view. Test it: an XPath that finds nothing fails the install.
- QWeb: `t-esc` / `t-raw` → `t-out`; website and report templates still exist under the same `id`.
- Every `ref()` / `env.ref` / `%(xmlid)d` points to a record that exists in the target.
- `ir.cron`: `numbercall` / `doall` per the version table; `model_id` and `code` still valid.
- Groups: `groups_id` / `group_ids`, `category_id` / `privilege_id`.
- Menus: parent menus still exist under the same xml id.

## Security (`security/`)
- `ir.model.access.csv`: every model and group xml id exists.
- Record rules: domains use fields that still exist.

## JavaScript and assets (`static/`)
- Module system: `odoo.define` (old) or ES modules with `@odoo-module` / the target's default; imports point to paths that exist in the target `web` addon.
- Owl components: lifecycle hooks, `patch` usage and registries as the target version defines them.
- SCSS variables and Bootstrap classes the target version still ships.

## Tests (`tests/`)
- Test base classes and tour APIs as the target version defines them.

## Data on existing databases
- Fields or models renamed, removed or changed type: the upgrade will not carry their data over by itself. List them in the plan's "Data impact"; write scripts under `migrations/<target version>/` only if the user asks.
