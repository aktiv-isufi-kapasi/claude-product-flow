# claude-product-flow

Shared agent skills for the Aktiv product development team, built around Odoo module work. The repo holds no application code: every skill is a markdown instruction file in the open Agent Skills format (`SKILL.md`), which Claude Code loads as a slash command and Codex and Cursor also read.

## Structure

```
skills/<name>/SKILL.md        one folder per skill; folder name = skill name = /command
skills/<name>/references/     optional detail the skill loads on demand
skills/<name>/scripts|assets/ optional helpers the skill runs (python-docx, openpyxl, Pillow)
install.sh                    symlinks each skills/<name>/ into ~/.claude/skills/ (and ~/.codex/skills/ when Codex is installed) and installs a post-merge hook
README.md                     user manual: install, concepts, one section per skill with examples
package.json                  name, version, description only (no build, no dependencies)
```

## How it is installed

- Team clones into `~/.claude/claude-product-flow` and runs `./install.sh`.
- `install.sh` creates a symlink `~/.claude/skills/<name> -> skills/<name>` for every skill, and the same in `~/.codex/skills/` when `~/.codex` exists (Cursor reads `~/.claude/skills` itself), then writes `.git/hooks/post-merge` so every `git pull` re-runs the install. It never overwrites a real (non-symlink) skill folder of the same name.
- Because they are symlinks, edits to an existing skill are live immediately. A new skill needs `install.sh` (or a pull) to get its symlink; the agent needs a restart to see it.
- Renaming or removing a skill and re-running the install (or pulling) deletes its now-broken symlink, from `~/.claude/skills/`, `~/.codex/skills/` and the old `~/.claude/commands/` layout.

## Skills

Names follow `aktiv-<area>-<skill>`; the areas are listed in the README's "Skill names" section. Keep to it for new skills.

| Stage | Skill | Purpose |
|---|---|---|
| Discovery | `/aktiv-project-scope-analysis` | Gap analysis of client material: every requirement classified Standard / Config / App / Custom / Not feasible / Unclear, with evidence; outputs .docx + .xlsx + client questions |
| Discovery | `/aktiv-project-user-story` | User story .docx in the Aktiv format, built with the bundled `scripts/us_lib.py` and `annotate.py` |
| Start | `/aktiv-project-start` | Load feature context, then module context, then any read-only reference modules |
| Start | `/aktiv-project-scaffold` | Create the per-feature folder structure (`_overview.md`, `<area>/<feature>/context.md`, `interface.md`, `tests.md`) |
| Task | `/aktiv-project-dev` | Single entry point for feature, bug, research or sync work; asks at most 3 gap questions, weighs implementation options, executes, then reviews for optimisation |
| Task | `/aktiv-market-research` | Conversational research on how other products solve a problem; always searches live, never from memory |
| Task | `/aktiv-module-sync` | Move one feature between module versions, feature-first rather than code migration |
| Task | `/aktiv-module-migrate` | Port a whole module to another Odoo version: dependency and OCA availability check, plan from the version table and target source, port every file with the manifest in standard key order, prove it installs and updates on a clean database with a log review; starts on its own from a "migrate X to <version>" request |
| Task | `/aktiv-db-migrate` | Upgrade a Community database with OCA OpenUpgrade, one major version at a time, on a neutralised copy: edition and coverage check, plan, run, fix, before/after data checks; Enterprise goes to Odoo's upgrade service |
| Task | `/aktiv-module-compatible` | Bring a sub-module in line with an updated core module; Breaking / Risk / Informational report |
| Task | `/aktiv-studio-module` | Data-only module for Odoo Online (Import Module, no custom Python) |
| Finish | `/aktiv-project-doc` | Update the module context file to current state only |
| Finish | `/aktiv-git-commit` | Structured, functional commit message (Current Behaviour / Expected Behaviour) with module versions from `__manifest__.py` |
| Release | `/aktiv-git-release` | Release only one task's / user story's commits from dev to a target: release branch + cherry-pick -x; staging `--no-ff` merge; production squashes to one commit, rebases onto latest production and fast-forwards (no merge commit); verifies task files match dev; never pushes |
| Finish | `/aktiv-pms-timesheet` | Timesheet entries for a day from every Claude Code and Codex session, commits in every repo, browser history, the day's files and dated terminal connections (SSH, VPN; host and time only), grouped by project (with path) and feature; asks when there is no evidence |
| Client | `/aktiv-client-query` | Draft a client-facing message for the information or decisions we need |
| Client | `/aktiv-client-mom` | Customer-ready Minutes of Meeting .docx in the Aktiv template from call notes or a transcript, built by the bundled `scripts/build_mom.py`; unclear items become `[TBC]`, listed in chat |

Typical flow: `/aktiv-project-start` → `/aktiv-project-dev` → `/aktiv-project-doc` → `/aktiv-git-commit`, then `/aktiv-pms-timesheet` at the end of the day.

## Concepts the skills share

**Context files.** Each module documents its current state (flow, models, behavior) in markdown. Two layouts are supported and skills check them in this order:
1. New structure: `_overview.md` at module level, plus `<area>/<feature>/context.md` per feature.
2. Old structure: a single `.md` named after the module (never `README.md` or `CHANGELOG.md`).

Skills always confirm a found context file with the user before using it, and never mix content across modules.

**Core compatibility marker.** A sub-module's context file can carry `Core compatibility: <core_module> <version>`. `/aktiv-module-compatible` reads it to find the range of core changes to check; `/aktiv-module-compatible` and `/aktiv-project-doc` update it after work is done.

**Module versions** are always read from `__manifest__.py`, never guessed or bumped. The one exception is `/aktiv-module-migrate`, which changes only the series part to the target version, as part of a plan the user confirms.

**Any Odoo version.** Every skill works on any Odoo version (16.0 to 20.0 and later, including Odoo Online `saas~` releases). The version is read from the module's `__manifest__.py` series, or asked. Version-specific syntax and APIs (list view tag, `attrs`, cron `numbercall`, `groups_id`/`group_ids`, grouped reads ...) live in one table, `skills/aktiv-project-dev/references/odoo-versions.md`, which the dev, sync, migrate, compatible and studio skills point to.

## Writing conventions for skills

Follow these when adding or editing a skill so all skills behave alike:

- **Frontmatter**: `name` equal to the folder name, and a one-sentence `description` of what it does and when to use it; agents show it in the skill list and use it to decide when the skill applies. Keep to these two fields so every agent can read the skill.
- **Agent-neutral**: write steps any agent can follow. Don't name one agent's tools or folders (`AskUserQuestion`, scratchpad, `~/.claude/...`); say what to do ("ask in one message", "a temporary folder"). Where a skill reads an agent's own files, as the timesheet reads session transcripts, cover each agent it supports.
- **Long detail goes in `references/`** and is pointed to from `SKILL.md`, so it loads only when needed.
- Sections in this order, as needed: `## Steps` (numbered), then format sections (`## Output`, `## Commit Message Format`, `## Entry Format` ...), then `## Rules` or `## Writing Rules`.
- **Prompts to the user** go in fenced blocks, with numbered choices (`1. Yes / 2. No (provide path) / 3. Don't have one`) and an Enter default where one makes sense (e.g. current working directory).
- **Version-neutral**: never hardcode an Odoo version or one version's syntax in a skill. Point to the version table, and add a row there when a new difference matters.
- **Ask rather than assume**: confirm paths, context files and anything unclear before writing.
- **Keep questions few**: only what is missing, in one message.
- **Functional over technical** in anything a non-developer reads (commits, timesheets, client queries, flows): no method, field, model or file names.
- **No em dashes** in generated output for commits, timesheets and client messages; use `:` or `-`.
- **Current state only** in context files: no history, changelogs or bug fix references.
- Files saved for the user go to `~/Desktop/<skill>_<YYYY-MM-DD>[_topic].txt`, plain text.

## Adding a new skill

1. Create `skills/aktiv-<area>-<skill>/SKILL.md` following the conventions above.
2. In `README.md`: add a row to "Which skill when" and "Skill names", a link in Contents, and a section in "Skill manual" (what it does, when to use it, what it asks, an example, what you get).
3. Run `./install.sh` locally to create the symlink, restart the agent, try it.
4. Commit and push; the team gets it on `git pull`.

## Keeping the README in sync

`README.md` is the team's user manual and must describe each skill exactly as its `skills/<name>/SKILL.md` behaves. Whenever a skill's steps, questions, output format or saved file changes, update its README section in the same commit. Examples in the README use realistic but generic data (`ak_sale_approval`, `S00046`, `Task #4521`), never real client names.
