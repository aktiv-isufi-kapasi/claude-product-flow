---
name: aktiv-db-migrate
description: "Upgrade an Odoo Community database to a newer version with OCA OpenUpgrade, one major version at a time, on a copy only: checks edition and module coverage, plans every step, runs the upgrade, fixes errors and proves the data with before/after checks. Use for Community databases; Enterprise goes through Odoo's own upgrade service."
---

Upgrade an Odoo **Community** database from one version to a newer one with OCA OpenUpgrade. The goal is an upgraded copy whose data is proven intact, with every step planned and confirmed. This skill never touches the live database.

## Steps

1. Ask for the starting point in one message:
   ```
   Database to upgrade? (name on this PostgreSQL server, or path to a dump + filestore)
   Target Odoo version? (e.g. 18.0)
   Odoo config file for this machine? (Enter for none)
   ```
   Read the current version from the database (`references/checks.md`, "Current version"). Never take it from memory or from the client.

2. Check it is Community. Run the edition check in `references/checks.md`. If any Enterprise module is installed, stop:
   ```
   This database has Enterprise modules installed (<list>). OpenUpgrade covers Community only.
   Enterprise databases are upgraded through Odoo's upgrade service (upgrade.odoo.com, or the Odoo.sh / Online upgrade).
   ```
   Downgrades are not possible: if the target is older than the current version, stop.

3. Work on a copy only. Create `<db>_ou_<target series>` from the database (or restore the dump into it) and copy the filestore. Back up the original first (`pg_dump -Fc` plus the filestore folder) unless the user gives an existing backup. Then neutralise the copy: `odoo-bin neutralize`, deactivate scheduled jobs and remove outgoing mail servers (`references/checks.md`, "Neutralise").

4. Work out the path. OpenUpgrade moves one major version at a time and never skips: 16.0 → 18.0 is 16.0 → 17.0, then 17.0 → 18.0. For each step, ask for (or find) the Odoo source of that step's target version and its addons path:
   ```
   Step <from> → <to>:
   Odoo <to> source (folder with odoo-bin)?
   OpenUpgrade <to> checkout? (Enter to clone https://github.com/OCA/OpenUpgrade, branch <to>, into <path>)
   Python environment for Odoo <to>? (Enter for <detected>)
   ```
   OpenUpgrade needs the latest `openupgradelib` in that environment. Ask before installing it:
   `pip install git+https://github.com/OCA/openupgradelib.git@master#egg=openupgradelib`

5. Check module coverage for every step, before running anything. List the installed modules (`references/checks.md`) and sort each one:
   - **Odoo standard:** look it up on that step's coverage page, `https://oca.github.io/OpenUpgrade/coverage_analysis/modules<from><to>.html` (e.g. `modules170-180.html`). "Done" and "Nothing to do" are covered. Empty means not covered: the step may fail or leave data inconsistent. Note renames and merges ("Renamed to", "Merged into"). If there is no coverage page for that step yet (e.g. 19.0 → 20.0), say so: OpenUpgrade does not support it yet.
   - **OCA and third-party modules:** a version for the step's target must exist (OCA branch, app store or vendor). Missing → blocker.
   - **Custom modules:** they need their code ported to each target version first: suggest `/aktiv-module-migrate`. If a step renames or removes fields they store data in, they also need migration scripts.
   - **Modules not needed any more:** offer to uninstall them on the copy before the first step, rather than migrating them.

6. Present the plan and wait:
   ```
   Database upgrade plan: <db> <current> → <target> (Community, on copy <db>_ou_<target>)

   Steps: <current> → <next> → ... → <target>
   Per step:
   - <from> → <to>: <n> modules installed; covered <n>; not covered: <list>; renamed/merged: <list>
   Blockers:
   - <module without a target version, uncovered standard module with data, custom module not yet ported>
   Plan for blockers: <uninstall on the copy / port with /aktiv-module-migrate / write scripts / accept the risk>
   Checks before and after: <the baseline list from references/checks.md>

   1. Proceed
   2. Adjust
   3. Stop at the plan
   ```

7. Record the baseline on the copy before the first step: the counts and totals in `references/checks.md`, "Baseline". Save them in a temporary folder (`<tmp>`).

8. Run one step at a time with the step's target source:
   ```
   <to>/odoo-bin -c <config> -d <db>_ou_<target> \
     --addons-path=<to>/odoo/addons,<to>/addons,<OpenUpgrade <to> checkout>,<OCA/third-party/custom for <to>> \
     --load=base,web,openupgrade_framework --update all --stop-after-init \
     --logfile=<tmp>/ou_<from>_<to>.log
   ```
   `openupgrade_framework` sets the upgrade path to the OpenUpgrade scripts by itself, as long as the OpenUpgrade checkout is in the addons path. Before each run, back up the copy (`pg_dump -Fc`) so a failed run can be restored and retried.

9. After each run, read the log from the top:
   - `ERROR` / `CRITICAL` / traceback: find the cause (bad data, missing script, unported module). Propose the fix: a data clean-up on the copy (show the SQL or shell code, run only on confirmation), a migration script for a custom module, or uninstalling a module. Restore the step's backup and run again. Expect several rounds.
   - `WARNING`: list the ones that come from the migration (missing fields, views that failed to load, modules not found) and decide with the user which matter.
   - Then compare the baseline (step 7): any count or total that changed is explained or fixed before the next step.

10. When the last step is done:
    - Start Odoo on the copy and check that it loads: log in, open the main apps, a few documents of each kind.
    - Compare the baseline one last time and show the result as a table (before, after, difference).
    - Suggest `database_cleanup` (OCA) to review the columns and tables OpenUpgrade kept for obsolete fields, only after the user has checked the data.

11. Hand over in a few lines: the steps run, what was fixed and how, the baseline comparison, modules uninstalled or not migrated, and what the user must check by hand. The upgraded copy stays neutralised; moving it to production is the user's decision and is never done by this skill.

## Rules

- **Community only.** Any Enterprise module installed means Odoo's upgrade service, not this skill.
- **Copy only.** Never run anything on the live database. Back up before the first step and before every run.
- **One major version at a time.** Never skip a version. Each step uses that step's target Odoo source and OpenUpgrade branch.
- **Coverage first.** Check every installed module against the coverage page of every step before running. An uncovered module with data is a blocker until the user decides.
- **Prove the data.** Baseline before, compare after every step; an unexplained difference stops the upgrade.
- **Ask before changing the system or the data.** Installing packages, cloning repositories, uninstalling modules, data clean-ups: each is shown and confirmed first.
- **Custom modules go through `/aktiv-module-migrate`** for their code; this skill handles the database.
- **Never push, never go live.** Leave the upgraded copy for the user to test and switch over.
