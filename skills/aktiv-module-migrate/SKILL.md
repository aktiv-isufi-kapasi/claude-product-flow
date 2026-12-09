---
name: aktiv-module-migrate
description: "Migrate a whole Odoo module from one version to another (e.g. 17.0 to 18.0, 18.0 to 19.0, any pair): checks dependencies, plans every change from the version table and the target source, ports all files, then proves it installs on a clean database of the target version. Use for a full port; use /aktiv-module-sync to move a single feature."
---

Migrate a whole module from one Odoo version to another. The goal is a module that installs and works on the target version, written the way that version expects, with every change planned and confirmed before it is made.

## Steps

1. Ask for the module and the target in one message:
   ```
   Module directory? (Press Enter for current: <cwd>)
   Target Odoo version? (e.g. 18.0, 19.0, saas~18.3)
   Where should the migrated module go?
   1. A new branch in this repository (Enter: <target series>, e.g. 19.0)
   2. Another directory (provide path)
   ```
   Read the source series from `__manifest__.py` (`17.0.1.4.0` → `17.0`). If the manifest has no series, ask. Several modules at once: ask for the list and migrate them in dependency order (a module before the modules that depend on it).

2. Check it is safe to start: `git status --porcelain` must be clean in the source. Never stash, reset or discard on the user's behalf. For option 1, create the target branch from the current commit; for option 2, copy the module there only after the plan is confirmed.

3. Find the context file (`_overview.md` first, then a single `.md` named after the module) and confirm it:
   ```
   Found: `<filename>`: is this the right context file for this module?
   1. Yes
   2. No (provide path)
   3. Don't have one
   ```
   Use it to understand what the module does, so the port keeps the behaviour, not just the code.

4. Ask where the target Odoo source is, so every check is made against real code:
   ```
   Path to the Odoo <target> source (the folder with odoo-bin)? Enterprise addons path, if needed?
   ```
   Never port from memory. If no target source is available, say so and stop at the plan.

5. Check dependencies. For each module in `depends`:
   - Standard Odoo: does it exist in the target source? Was it renamed, merged or split?
   - Other custom or third-party modules: is a target-version copy available (path, branch or app store)? A missing one blocks the install: list it and ask.
   - Models, fields, groups, views and records the module uses from its dependencies (`_inherit`, `inherit_id`, `ref()`, XPaths, `env.ref`): do they still exist in the target? Grep the target source for each.

6. Build the migration plan. Go through every file using `references/checklist.md` and the version table in `../aktiv-project-dev/references/odoo-versions.md`, for every series between source and target (17.0 → 19.0 means checking 17 → 18 and 18 → 19). For anything not covered there, compare the source and target versions of the Odoo code the module touches. Present it before changing anything:
   ```
   Migration plan: <module> <source> → <target>

   Blockers (must be solved first):
   - <missing dependency or removed model, and the proposed way round it>

   Changes:
   - Manifest: version series <source> → <target>, depends <changes>
   - Views (<n> files): <e.g. tree → list, attrs → invisible="...">
   - Python (<n> files): <e.g. overridden method renamed in core, groups_id → group_ids>
   - Data / security / cron: <...>
   - JS / assets: <...>

   Data impact (existing databases):
   - <fields or models whose stored data the Odoo upgrade will not carry over, or "none">

   1. Proceed
   2. Adjust
   3. Stop at the plan
   ```

7. On confirmation, port the files. Keep the module's behaviour and structure; change only what the target version needs. Follow the dev rules: extend views rather than replacing elements, `super()` instead of copied core code, no leftover code for the old version.

8. Prove it installs. Ask for a database name you are allowed to create (Enter for `migrate_<module>_<series>`), then install on a fresh database of the target version:
   ```
   <target>/odoo-bin -c <config or none> -d <new db> --addons-path=<target addons>,<deps>,<module parent> -i <module> --stop-after-init --without-demo=all
   ```
   Fix every error and warning that comes from the module (view validation, missing fields, deprecated calls, access rights), and rerun until it installs cleanly. If the module has tests, also run them with `--test-enable`. Never install on a database that holds real data.

9. Hand over in a few lines:
   - what changed, by area
   - the install result
   - data impact on existing databases, and whether migration scripts are needed (written only if the user asks)
   - anything left for the user: dependencies still to migrate, behaviour to check by hand

   Then suggest the next steps: `/aktiv-project-doc` to update the context file for the new version, `/aktiv-module-compatible` if a sub-module depends on this one, `/aktiv-git-commit` to commit.

## Rules

- **Whole module, any pair of versions.** Forward or backward, one series or several. Check every series in between, never only the end points.
- **Real source, not memory.** Every change is backed by the target version's code or the version table. If unsure, grep the target source or ask.
- **Plan before code.** Nothing is changed until the plan is confirmed. Blockers are solved, or explicitly accepted, before porting.
- **Behaviour stays the same.** The port changes how the module is written, not what it does. If the target version makes a behaviour impossible or already provides it as standard, say so in the plan and let the user decide.
- **Manifest version:** change only the series part, to the target (`17.0.1.4.0` → `18.0.1.4.0`), as part of the confirmed plan. Never bump the rest.
- **No migration scripts unless asked.** List the data impact instead. The database itself is upgraded by Odoo's upgrade service or platform, not by this skill.
- **Clean test database only.** Install tests run on a new, empty database. Never on production or a copy with real data unless the user asks, and then only neutralised.
- **Never push.** Leave the result committed or uncommitted as the user chooses.
