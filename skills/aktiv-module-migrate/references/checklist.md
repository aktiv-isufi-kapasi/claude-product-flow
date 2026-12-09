# Migration checklist

Go through every file of the module. For each item, compare against the target
version's source and the version table (`../../aktiv-project-dev/references/odoo-versions.md`).
Repeat for every series between source and target.

## Manifest (`__manifest__.py`)
- `version`: series part set to the target (`18.0.1.4.0` → `19.0.1.4.0`).
- `depends`: every module still exists in the target, under the same name.
- `data`, `demo`, `assets`: every listed file exists; asset bundle names still exist in the target.
- `license`, `installable`, `auto_install`: still valid keys and values.
- Key order: as in "Manifest key order" below.

## Manifest key order

Order the keys as Odoo's module template (`odoo-bin scaffold`) does, with the
other standard keys after them. Keep only keys the module already has; never
add, drop or change a value just to fill the list. Keep comments with their key.

1. `name`
2. `summary`
3. `description`
4. `author`
5. `maintainers`
6. `website`
7. `category`
8. `version`
9. `depends`
10. `external_dependencies`
11. `data`
12. `demo`
13. `qweb` (old versions only)
14. `assets`
15. `images`
16. `price`, `currency`
17. `installable`
18. `application`
19. `auto_install`
20. `pre_init_hook`, `post_init_hook`, `uninstall_hook`, `post_load`
21. `license`

Any other key goes just before `license`. If the repository already follows
another order across its modules (e.g. OCA's), keep the repository's order and
say so in the plan.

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

## Post-migration validation

Read the install and update logs line by line. Look for:
- **Install errors:** tracebacks, `ParseError`, `ValidationError`, `Element ... cannot be located in parent view` (XPath), `Field ... does not exist`, `External ID not found`, `Missing dependencies`, `not installable`, `KeyError`, `ImportError`.
- **Model warnings:** `have no access rules` (model with no access line), `Two fields (...) of ... have the same label`, unknown field parameters, inconsistent `compute_sudo` / `store` on related or computed fields.
- **View warnings:** `Error-prone use of @class`, images without `alt`, buttons or fields that refer to things that no longer exist, invalid view lines.
- **Deprecation warnings** (`DeprecationWarning`, `is deprecated`): a call that still works in the target but will break in the next version. Fix it now, using the version table.
- **Data and translation warnings:** records that could not be loaded or updated, duplicated xml ids.
- **Python warnings at import** (removed imports, `SyntaxWarning`).
- **Tests:** every `FAIL` and `ERROR` in the test summary, and tours that time out.

Also check, after install:
- The module's state is `installed` (`SELECT name, state FROM ir_module_module WHERE name = '<module>'`).
- Each menu and main view of the module opens (load the action once, or run a short tour if the module has one).

## Data on existing databases
- Fields or models renamed, removed or changed type: the upgrade will not carry their data over by itself. List them in the plan's "Data impact"; write scripts under `migrations/<target version>/` only if the user asks.
