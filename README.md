# claude-product-flow

Agent skills for the Aktiv team working on Odoo projects. Each skill (`/aktiv-project-start`, `/aktiv-project-dev`, `/aktiv-git-commit` ...) walks the AI agent through one part of the job in the same way for everyone on the team. They are built and tested in Claude Code, and use the open `SKILL.md` format that Codex and Cursor also read (see [Other agents](#other-agents)).

This README is the user manual: how to install, the ideas the skills share, and a page per skill with what it asks, an example and what you get back.

## Contents

- [Install](#install)
  - [Other agents](#other-agents)
- [Quick start](#quick-start)
- [Concepts](#concepts)
- [Which skill when](#which-skill-when)
- [Skill manual](#skill-manual)
  - Starting work: [/aktiv-project-start](#aktiv-project-start) · [/aktiv-project-scaffold](#aktiv-project-scaffold)
  - Doing a task: [/aktiv-project-dev](#aktiv-project-dev) · [/aktiv-market-research](#aktiv-market-research) · [/aktiv-module-sync](#aktiv-module-sync) · [/aktiv-module-migrate](#aktiv-module-migrate) · [/aktiv-db-migrate](#aktiv-db-migrate) · [/aktiv-module-compatible](#aktiv-module-compatible)
  - Finishing work: [/aktiv-project-doc](#aktiv-project-doc) · [/aktiv-git-commit](#aktiv-git-commit) · [/aktiv-git-release](#aktiv-git-release) · [/aktiv-pms-timesheet](#aktiv-pms-timesheet)
  - Discovery and specs: [/aktiv-project-scope-analysis](#aktiv-project-scope-analysis) · [/aktiv-project-user-story](#aktiv-project-user-story)
  - Odoo Online: [/aktiv-studio-module](#aktiv-studio-module)
  - Talking to the client: [/aktiv-client-query](#aktiv-client-query) · [/aktiv-client-mom](#aktiv-client-mom)
- [A day with the skills](#a-day-with-the-skills)
- [Skill names](#skill-names)
- [Contributing a skill](#contributing-a-skill)

---

## Install

```bash
git clone https://github.com/aktiv-isufi-kapasi/claude-product-flow ~/.claude/claude-product-flow
cd ~/.claude/claude-product-flow && ./install.sh
```

Restart Claude Code. Type `/aktiv` in Claude Code to see the skills. If Codex is installed (`~/.codex` exists), the skills are linked there too.

Some skills build Word and Excel files (`/aktiv-project-user-story`, `/aktiv-project-scope-analysis`). They need a Python with `python-docx`, `openpyxl` and `Pillow`, which an Odoo virtualenv usually has.

### Update

```bash
cd ~/.claude/claude-product-flow && git pull
```

A post-merge hook re-runs the install after every pull: new skills are added, and links for renamed or deleted skills are removed. Restart your agent if a skill was added.

### Other agents

The skills are plain `SKILL.md` folders in the open Agent Skills format, so other agents can use them:

| Agent | How to install | How to run a skill |
|---|---|---|
| Claude Code | `./install.sh` (links into `~/.claude/skills`) | `/aktiv-git-commit` |
| Codex (CLI or IDE) | `./install.sh` links into `~/.codex/skills` when Codex is installed. Install Codex first, or re-run `./install.sh` after. | `$aktiv-git-commit`, or pick it from `/skills`; Codex also uses a skill on its own when the task matches its description |
| Cursor | Cursor 2.4 and later read `~/.claude/skills`, so `./install.sh` is enough. If the skills don't appear, link the folders into `~/.cursor/skills` the same way. | `/aktiv-git-commit` in Agent chat |
| Agents without skill support (Grok, web chats) | Nothing to install | Paste the skill's `SKILL.md` into the chat as instructions. Skills with scripts (MOM, user story, scope analysis) need an agent that can run commands. |

The skills are instructions, so results depend on the model. On an agent other than Claude Code, check the output closely the first time, above all for `/aktiv-db-migrate` and `/aktiv-git-release`. `/aktiv-pms-timesheet` reads both Claude Code and Codex sessions; work done only in Cursor shows up through its commits, files and browser history.

### Uninstall

```bash
find ~/.claude/skills ~/.claude/commands ~/.codex/skills -maxdepth 1 -lname '*claude-product-flow*' -delete 2>/dev/null
rm -rf ~/.claude/claude-product-flow
```

---

## Quick start

```
New chat
  → /aktiv-project-start      load module context

Have a task
  → /aktiv-project-dev        describe your task, AI clarifies if needed, then builds

Done with task
  → /aktiv-project-doc        update context file
  → /aktiv-git-commit         generate commit message

End of day
  → /aktiv-pms-timesheet      write up the day's work
```

Anything you type after a command is passed to it, so `/aktiv-project-dev approval ignores discount changes` or `/aktiv-pms-timesheet yesterday` work in one line.

---

## Concepts

### Context files

The skills work from a short markdown file that describes how a module works **right now**: its flow, models and behaviour. Claude reads this instead of the whole module, which keeps sessions focused and cheap. Two layouts are supported, checked in this order:

**New structure** (created by `/aktiv-project-scaffold`), one folder per feature:
```
ak_sale_approval_custom/
  _overview.md                  module purpose, dependencies, feature list
  rules/
    discount/
      context.md                what the feature does, trigger, models, edge cases
      interface.md              inputs, outputs, guarantees to other features
      tests.md                  test scenarios for QA
```

**Old structure**: one `.md` file named after the module, e.g. `ak_sale_approval.md`. `README.md` and `CHANGELOG.md` are never treated as context files.

Rules every skill follows:
- A found context file is always confirmed with you before it is used.
- One module, one context file. Content is never mixed across modules.
- Context files hold current behaviour only: no history, changelog or bug-fix notes. `/aktiv-project-doc` keeps them that way.

### Odoo versions

Every skill works on any Odoo version, from 16.0 to 20.0 and later, including Odoo Online `saas~` releases. Skills read the version from the module's `__manifest__.py` (`18.0.1.2.0` is Odoo 18.0) and write code for that version only, asking when it isn't clear. What changes between versions (list view tag, visibility syntax, scheduled job fields, user group fields, grouped reads, product packagings and units of measure) is kept in one table, `skills/aktiv-project-dev/references/odoo-versions.md`, checked against the Odoo source of each version. `/aktiv-module-sync` and `/aktiv-module-migrate` use it to plan a move between any two versions, and `/aktiv-module-compatible` uses it when a core module moves to a new version.

### Core compatibility marker

A sub-module that extends a core module records which core version it was last made compatible with, as one line in its context file:

```
Core compatibility: ak_sale_approval 18.0.2.3.0
```

`/aktiv-module-compatible` reads it to know which core changes to check. `/aktiv-module-compatible` and `/aktiv-project-doc` update it once the work is done.

### How skills talk to you

- Questions come with numbered answers. Reply with the number (`1`) or type your own answer.
- Where a question shows **Enter** as an option (e.g. "Press Enter to use current directory"), an empty reply takes that default.
- Skills ask only for what they can't find themselves, and never write files without showing you what they will do first.
- Module versions always come from `__manifest__.py`. No skill bumps a version; `/aktiv-module-migrate` only changes the series to the target version (`17.0.1.4.0` → `18.0.1.4.0`) once you confirm its plan.

---

## Which skill when

| You want to... | Use |
|---|---|
| Start a new chat on a module | `/aktiv-project-start` |
| Set up context files for a module that has none | `/aktiv-project-scaffold` |
| Build a feature, fix a bug or make a change | `/aktiv-project-dev` |
| Explore an idea before deciding to build it | `/aktiv-market-research` |
| Agree how a feature works for the user before building it | `/aktiv-project-dev` (it shows the user journey first) |
| Bring one feature from v18 to v19 (or any version to another) | `/aktiv-module-sync` |
| Port a whole module to another Odoo version | `/aktiv-module-migrate` |
| Upgrade a Community database to a newer Odoo version | `/aktiv-db-migrate` |
| Update a sub-module after its core module changed | `/aktiv-module-compatible` |
| Record what the module does now, after development | `/aktiv-project-doc` |
| Write the commit message | `/aktiv-git-commit` |
| Release a task from dev to staging or production | `/aktiv-git-release` |
| Fill in your timesheet | `/aktiv-pms-timesheet` |
| Ask the client for something that blocks you | `/aktiv-client-query` |
| Send the client minutes of a call | `/aktiv-client-mom` |
| Turn client material (SOW, spec, wireframes) into a gap analysis | `/aktiv-project-scope-analysis` |
| Write a user story document for a customization | `/aktiv-project-user-story` |
| Build a module for Odoo Online (no custom Python) | `/aktiv-studio-module` |

**`/aktiv-market-research` vs `/aktiv-project-dev`**
- Still exploring, haven't decided: `/aktiv-market-research`
- Decided: `/aktiv-project-dev`. For a feature that changes screens, it first shows the user journey and waits for your OK. Say "flow only" to stop there.

**`/aktiv-project-scope-analysis` vs `/aktiv-project-user-story` vs `/aktiv-project-dev`**
- Client sent material, need to know what is standard, an app, custom or not possible: `/aktiv-project-scope-analysis`
- A customization is agreed and needs a formal story document: `/aktiv-project-user-story`
- Just want the user journey for a feature, in chat: `/aktiv-project-dev <feature> flow only`

**`/aktiv-module-sync` vs `/aktiv-module-migrate` vs `/aktiv-module-compatible`**
- One feature, another version of the same module: `/aktiv-module-sync`
- The whole module, to another Odoo version: `/aktiv-module-migrate`
- A Community database, to a newer Odoo version: `/aktiv-db-migrate` (port its custom modules with `/aktiv-module-migrate` first)
- Core module moved on, the module that depends on it must catch up: `/aktiv-module-compatible`

---

## Skill manual

### Starting work

#### /aktiv-project-start

Loads the context for the module you're about to work on, so Claude knows the module before you describe the task.

**Use it:** at the start of every new chat.

**It asks:**
1. Development directory (Enter = current directory).
2. What you're working on (optional). If it matches a feature folder, that feature's `context.md` is read first.
3. Confirms the module context file it found.
4. Whether there is a reference or dependency module to load too. Reference modules are read-only. You can add as many as you need.

**Example:**
```
You:    /aktiv-project-start
Claude: What is the development directory? (Press Enter to use current directory: /home/odoo/v18/ak_sale_approval_custom)
You:    ⏎
Claude: What are you working on? (e.g. "discount rule", "assignment flow"). Press Enter to skip
You:    discount rule
Claude: Feature context: rules/discount/context.md
        - Sends a quotation for manager approval when a line discount is above the team limit
        - Re-checks on every change to the order lines
        Found: `_overview.md` — is this the right context file? 1. Yes 2. No 3. Don't have a context file
You:    1
Claude: Is there a reference or dependency module I should also be aware of? 1. Yes 2. No
You:    1 → /home/odoo/v18/ak_sale_approval
Claude: ak_sale_approval (read-only reference): ... Context loaded. What are we working on?
```

**Tip:** no context file yet? Say "Don't have a context file" and run `/aktiv-project-scaffold` after.

#### /aktiv-project-scaffold

Creates the new-structure folders and empty template files for a module. It only writes the headings; you or `/aktiv-project-doc` fill in the content.

**Use it:** once per module, when it has no context files yet. Run it again to add new features.

**It asks:**
1. Module directory, module name and version.
2. Whether it depends on a base module. If so, the base module gets an `interface.md` only, because it is read-only.
3. The features, grouped by area.
4. Shows the tree it will create and waits for your OK.

**Example:**
```
You:    /aktiv-project-scaffold
Claude: Module name and version? (e.g. ak_sale_approval_custom v19)
You:    ak_sale_approval_custom v18
Claude: Does this module inherit from or depend on another module? 1. Yes 2. No
You:    1, ak_sale_approval
Claude: List the features to scaffold, grouped by area.
You:    rules: discount, margin, credit_limit
        notifications: manager_email
Claude: Will create:
          ak_sale_approval_custom/_overview.md
          ak_sale_approval_custom/rules/discount/{context,interface,tests}.md
          ... 
          ak_sale_approval/interface.md
        Proceed? 1. Yes 2. Adjust
```

**You get:** the folder tree, then next steps: fill `_overview.md`, fill `context.md` for the features you're working on, and fill `tests.md` before QA.

---

### Doing a task

#### /aktiv-project-dev

The single entry point for development. Give it anything, from one line to a full spec. It checks both what should happen (functional) and where in the code (technical), asks only what's missing, then does the work.

**Use it:** for any feature, bug or change.

**What happens:**
1. It sorts the task into Feature, Bug, Research or Sync.
2. It checks for gaps. For a bug, for example: expected vs actual behaviour, where it breaks, any traceback. Anything already in the loaded context is not asked again.
3. If something is missing, it asks at most 3 one-line questions in one message. If nothing is missing, it starts straight away.
4. It reads the module's Odoo version from `__manifest__.py` (or asks) and writes code for that version only. Before coding, it also checks what already exists (standard Odoo, installed modules, project helpers). When there is more than one sensible way to build it, it shows the options with a recommendation and waits for your pick.
5. It does the work. For a feature that changes what users see, it first shows the user journey (where it appears, what triggers it, the steps, what changes on existing screens, the outcome) in plain language and waits for your OK before building. Add "flow only" to get just the journey, e.g. to agree it with the client. Bugs are diagnosed from both angles and a fix is proposed.
6. It reviews its own change for optimisation (no database calls in loops, reuse instead of copies, no leftover trial code) and hands over in a few lines.

**How it changes Odoo:** it extends views instead of replacing their elements (the old element is hidden, the new one added next to it), never patches a module's view directly in the database, tests on a neutralised copy of production, and proves any production data change on a copy with before/after checks first.

**What it never does on its own:** change the manifest `version`, write migration scripts, edit a shared core module such as `ak_sale_approval` inside a client repo, commit tests written only to check the work, or update the context file (that's `/aktiv-project-doc`). Branches are brought up to date with rebase, not merge, and nothing is pushed.

**Example (thin input):**
```
You:    /aktiv-project-dev approved quotations can be confirmed after the discount is raised
Claude: 1. Does it happen when the discount is changed on an existing line, or when a new line is added?
        2. Any error, or does it just confirm?
You:    existing line, no error
Claude: (diagnoses, proposes the fix, implements after you agree)
```

**Example (enough detail, no questions):**
```
You:    /aktiv-project-dev When the discount on an approved quotation is raised above the team limit, set it back to Waiting Approval and notify the sales manager. Module ak_sale_approval_custom.
Claude: (goes straight to the functional flow and implementation)
```

**Tip:** run `/aktiv-project-start` first so `/aktiv-project-dev` doesn't need to ask about the module.

#### /aktiv-market-research

A brainstorming partner for product ideas. It searches the web live (app stores, competitor sites, reviews, forums, demos) and never answers from memory, because products change all the time.

**Use it:** before deciding what to build.

**Three ways in:**
- **Specific idea:** "Would a guided wizard for first-time configuration help?" It checks how others do it, what works and what doesn't.
- **A direction:** "Something to reduce quoting errors." It surveys what exists and gives options to react to.
- **Blank slate:** "What are we missing?" It reads the product context, then looks for features that similar products have and this one doesn't.

**It asks:** the development directory or a product description, and confirms the context file. Without one, it asks 2 to 3 questions about what the product does and who uses it.

**You get:** a conversation, not a report. Every answer ends with a question to narrow or widen the search. Ask for a deep dive and it runs several targeted searches and checks each claim against more than one source.

#### /aktiv-module-sync

Brings a feature from one version of a module to another. It works feature-first: it understands what the feature does, then builds it the way the target version is built. It does not copy code across.

**Use it:** for example, when a feature built in v18 is needed in v19.

**It asks:**
1. Source directory (where the feature exists).
2. Target directory (where it should go).
3. A feature reference: commit hash, commit message or plain description.
4. Confirms the context file in each directory, and the feature context if you use the new structure.

**You get:** an implementation plan for the target version, and no code until you confirm it. It reads code only where the two versions really differ, and asks you before reading more.

**Example:**
```
You:    /aktiv-module-sync
        Source: /home/odoo/v18/ak_sale_approval   Target: /home/odoo/v19/ak_sale_approval
        Feature: 3f2a91c
Claude: Plan for v19: ... Proceed?
```

#### /aktiv-module-migrate

Ports a whole module to another Odoo version, for example 17.0 to 18.0 or 18.0 to 19.0, forward or backward, one version or several. It checks OCA dependencies first, plans every change from the shared version table and the target version's real Odoo source, ports all the files, then proves the module installs and updates on a clean database of the target version, with the logs reviewed for warnings.

**Use it:** when a client moves to a new Odoo version, or a module is needed on another version. For a single feature, use `/aktiv-module-sync`. It also starts on its own when you just ask, e.g. "migrate ak_sale_approval to 19"; it then asks only for what the request didn't say.

**It asks:**
1. Module directory, target version, and where the result goes (a new branch, Enter = the target series, or another directory). It reads the current version from `__manifest__.py`.
2. Confirms the context file, so the port keeps the behaviour, not just the code.
3. Where the target Odoo source is. It never ports from memory; without the source it stops at the plan.
4. A name for the throwaway test database.

**What happens:**
1. Checks every dependency exists in the target version, and every model, field, view and record the module uses from them.
2. Checks OCA dependencies (and theirs) on the OCA branch for the target version: available, not installable yet, missing, or with a migration pull request open. A missing one is a blocker: you choose to wait, port it ourselves, replace it or drop the feature.
3. Goes through every file with a checklist (manifest, Python, views, data, security, JS, tests) for every version in between.
4. Shows the plan: blockers, changes by area, and the data impact on existing databases. Nothing changes until you confirm.
5. Ports the files, changing only what the target version needs, and puts the manifest keys in Odoo's standard order (values unchanged; a repository that already uses another order, such as OCA's, keeps it).
6. Installs the module on a fresh database, then updates it, and reads both logs: every error and warning is traced to the module, a dependency or core Odoo. The module's own are fixed until both runs are clean; tests run too, if it has any. You get a validation table of what was found and what was fixed.

**You get:** the migrated module, the validation result (install, update, tests, warnings left with their reason), and a short list of what's left: data impact, OCA or other dependencies still to migrate, behaviour to check by hand. It changes only the version series in the manifest (`17.0.1.4.0` → `18.0.1.4.0`), writes migration scripts only if you ask, never touches a database with real data and never pushes.

**Example session:**
```
You:    /aktiv-module-migrate
Claude: Module directory? (Press Enter for current: /home/odoo/projects/sale_approval/ak_sale_approval_custom)
        Target Odoo version? (e.g. 18.0, 19.0, saas~18.3)
        Where should the migrated module go? 1. New branch (Enter: 19.0)  2. Another directory
You:    (Enter), 19.0, 1
Claude: Found: `ak_sale_approval_custom.md`: is this the right context file? 1. Yes 2. No 3. Don't have one
You:    1
Claude: Path to the Odoo 19.0 source?
You:    /home/odoo/odoo-versions/19
Claude: OCA dependencies for 19.0:
        | sale_order_type | OCA/sale-workflow | Available | - |
Claude: Migration plan: ak_sale_approval_custom 18.0 → 19.0
        Blockers: ak_sale_approval has no 19.0 version yet → migrate it first
        Changes:
        - Manifest: 18.0.1.4.2 → 19.0.1.4.2, keys in standard order
        - Python (2 files): unique rule moved to the new constraint syntax, groups_id → group_ids
        - Data: approval email job unchanged
        Data impact: none
        1. Proceed  2. Adjust  3. Stop at the plan
You:    (migrates ak_sale_approval first, then) 1
Claude: (ports the files, installs and updates on migrate_ak_sale_approval_custom_19)
        Post-migration validation: Install OK, Update OK, Tests 6 passed
        | ERROR | module | XPath on the quotation form not found | Fixed |
        | WARNING | module | two fields with the same label | Fixed |
```

Then update the context file with `/aktiv-project-doc` and commit with `/aktiv-git-commit`.

#### /aktiv-db-migrate

Upgrades an Odoo **Community** database to a newer version with OCA OpenUpgrade, on a neutralised copy, one major version at a time (16.0 → 18.0 runs 16.0 → 17.0, then 17.0 → 18.0). It plans every step, runs the upgrade, fixes errors and proves the data is intact with before/after checks.

**Use it:** when a Community client moves to a newer Odoo version. Enterprise databases go through Odoo's own upgrade service; the skill checks the edition first and stops if Enterprise modules are installed.

**It asks:**
1. The database (name or dump), the target version and the Odoo config file. It reads the current version from the database itself.
2. For each step: the Odoo source of that version, the OpenUpgrade checkout (it can clone it) and the Python environment. It asks before installing `openupgradelib`.

**What happens:**
1. Backs up the original, makes a copy and neutralises it (scheduled jobs off, mail servers removed). It never runs on the live database.
2. Checks every installed module against OpenUpgrade's coverage page for every step: covered, not covered, renamed or merged. It also checks that OCA and third-party modules have a target version, and that custom modules are ported (it points you to `/aktiv-module-migrate`).
3. Shows the plan with blockers and waits for your OK.
4. Records a baseline (record counts, sales and accounting totals, stock on hand), runs each step, reads the log, proposes fixes and reruns from the step's backup until it is clean, then compares the baseline.
5. Starts Odoo on the result and checks it loads.

**You get:** an upgraded, neutralised copy, a before/after table of the baseline, and a short list of what was fixed, what was uninstalled and what to check by hand. Going live stays your decision.

**Example plan:**
```
Database upgrade plan: example_trading 16.0 → 18.0 (Community, on copy example_trading_ou_18.0)
Steps: 16.0 → 17.0 → 18.0
- 16.0 → 17.0: 74 modules installed; covered 70; not covered: none; renamed: 2
- 17.0 → 18.0: 74 modules; covered 72; not covered: 1 OCA module with no 18.0 version yet
Blockers: ak_sale_approval_custom not ported to 17.0 and 18.0 → run /aktiv-module-migrate first
1. Proceed  2. Adjust  3. Stop at the plan
```

#### /aktiv-module-compatible

Checks a sub-module against an updated core module and fixes what broke. It covers technical changes (methods it overrides that changed or were removed, new parameters) and functional ones (changed flows, new rules).

**Use it:** after the core module (e.g. `ak_sale_approval`) is updated and a module built on it must catch up.

**It asks:**
1. Sub-module directory and core module directory.
2. Confirms both context files.
3. Uses the `Core compatibility:` marker to suggest the version range to check. Without a marker, it asks for a commit reference or a description.

**You get** a report, then a choice: fix breaking issues now, decide per item, or keep only the report.
```
Compatibility Report
──────────────────
Breaking:
- Core renamed the approval check: sub-module override no longer runs → re-point override
Risk:
- Core added a company check on approval rules → review multi-company rules
Informational:
- Core added approval levels → sub-module can expose them later
```

After the fixes, it offers to update the marker to the current core version, so the next check starts from there. Each fix is proposed and confirmed before it is written.

**Example session:**
```
You:    /aktiv-module-compatible
Claude: Sub-module directory? (the module that extends/depends on core)
You:    /home/odoo/projects/helpdesk/ak_helpdesk_sla_custom
Claude: Core module directory? (the base module that was updated)
You:    /home/odoo/projects/helpdesk/ak_helpdesk_sla
Claude: Found: `ak_helpdesk_sla_custom.md` for the sub-module, `ak_helpdesk_sla.md` for core. Correct?
        1. Yes  2. No (provide path)  3. Don't have one
You:    1
Claude: Sub-module was last made compatible with: ak_helpdesk_sla 18.0.2.3.0
        Core module is now at: 18.0.2.5.1
        Check changes between these two versions?
        1. Yes  2. No, provide a different reference  3. I'll describe changes manually
You:    1
Claude: Compatibility Report
        ──────────────────
        Breaking:
        - Core now computes the SLA deadline in a new step: the sub-module's weekend-skip override no longer runs → move it to the new step
        Risk:
        - Core pauses the SLA while a ticket waits on the customer → check the sub-module's escalation emails respect the pause
        Informational:
        - Core added SLA priorities → the sub-module can use them for escalation later
        How do you want to proceed?
        1. Fix breaking issues now  2. Review all and decide per item  3. Just the report for now
You:    1
Claude: Breaking 1: move the weekend-skip rule to core's new deadline step, keeping the holiday calendar check. Apply?
You:    yes
Claude: (applies the fix, checks no override is left pointing at a removed method)
        Update compatibility marker to ak_helpdesk_sla 18.0.2.5.1?
        1. Yes  2. No
You:    1
```

Then test the sub-module on a database with the new core, and commit with `/aktiv-git-commit`.

---

### Finishing work

#### /aktiv-project-doc

Brings the module's context file up to date after development. It describes how the module works now, never what changed.

**Use it:** after finishing a feature or fix, before `/aktiv-git-commit`. Context files are only updated when you run it, never automatically after each change.

**What happens:**
1. Asks for the directory and confirms the context file.
2. Finds the last commit that touched the context file and suggests "changes since then" as the range. You can give another commit or describe the changes yourself. If commits were squashed or rebased and the range comes back empty, it checks `git reflog` before concluding nothing changed.
3. Shows which sections it will update and how, and waits for your OK.
4. Writes only those sections, in the file's existing style, and removes gotchas the change resolved.
5. If it already made a context file commit earlier in the session, it offers to amend that commit instead of adding another one.
6. Offers to update the `Core compatibility:` marker, or to add one if the module depends on a core module.

**Example proposal:**
```
I'll update these sections:
- Discount rule: raising the discount on an approved quotation sends it back for approval
- Edge cases: add discounts changed after approval
Proceed? 1. Yes 2. No (adjust)
```

#### /aktiv-git-commit

Writes a structured commit message from your changes, in the team format, so anyone can read from the log what the problem was and how it behaves now.

**Use it:** when the work is ready to commit.

**It asks:** change type (it suggests one), task ID and task name. Press Enter to skip the task. If the behaviour before the change isn't clear from the diff, it asks what happens today.

**Several commits:** when your changes touch several modules or unrelated features, it proposes one commit per module and feature. Say so if you want a single commit instead.

**Run it again to commit:** if it just showed you a message and nothing has changed since, running `/aktiv-git-commit` again commits that message as shown.

**Format:**
```
[TYPE] #<task_id> | module[version], module[version]: <Short description>

Current Behaviour:
- <What happens before this change>

Expected Behaviour:
- <What happens after this change>

Task #<task_id>, <Task Name>
```

**Types:** `[ADD]` new feature · `[IMP]` improvement · `[FIX]` bug fix · `[HOTFIX]` urgent production fix · `[REL]` release (may list released items instead of the two sections).

**Example:**
```
[FIX] #4521 | ak_sale_approval_custom[18.0.1.4.2]: Re-check approval when the discount changes

Current Behaviour:
- An approved quotation can have its discount raised above the limit and still be confirmed without a new approval

Expected Behaviour:
- Raising the discount above the limit on an approved quotation sends it back for manager approval

Task #4521, Sale approval fixes
```

**Rules it follows:** subject under 72 characters and about the outcome. Bullets in plain language a non-developer understands, with no method, field, model or file names. No em dashes. Versions taken exactly from `__manifest__.py`. No `Co-Authored-By` or any other AI attribution line. Tests written only to check the work are left out of the commit.

#### /aktiv-git-release

Releases one task or user story from dev to staging or production **through git only**, so nothing is copied by hand and no file gets left behind. Only the commits for that task are released, even if dev has other unreleased work.

**Use it:** every time code goes from dev to staging or production. Never copy module folders between branches or servers.

**It asks:**
1. Repository directory. It stops if there are uncommitted changes. If you are in the middle of a merge with conflicts, it helps you resolve them file by file instead (checking the standard Odoo source for view conflicts) and lets you confirm before the merge commit.
2. Source branch (Enter = `dev`), target branch, and the task ID(s) or user story number(s), e.g. `4521` or `US-05`.
3. Whether the target is staging (merge only) or production (one squashed commit, rebased onto latest production, no merge commit). For production, also whether to include the project context file in that commit.

**What happens:**
1. **Finds the task's commits** on dev that aren't on the target yet, by the task ID in the commit message (`#4521` in the subject or `Task #4521` in the footer, as `/aktiv-git-commit` writes them) or the user story number. Commits already released are skipped.
2. **Checks dependencies:** it lists other dev commits that touch the same files. These are the files that would otherwise go missing. You choose to include them, leave them out, or stop.
3. **Shows the plan** (commits, files, versions) and waits for your OK.
4. **Builds `release/<target>-<id>`** from the latest target and applies only those commits, each one recording the dev commit it came from. If there's a conflict, it stops and asks; it never resolves conflicts silently.
5. **Production only:** squashes the task commits into one, in the `/aktiv-git-commit` format, listing the dev commits it came from, then rebases it onto the latest production. **Staging:** no squash, no rebase.
6. **Verifies:** every task file is identical to dev, no other files changed, module versions look right, and Python and XML files load.
7. **Merges** the release branch into the target. Production: fast-forward only, so production gains exactly one commit for the task and no merge commit. Staging: `--no-ff` with a `[REL]` message.

**You get:** the release merged on your local target branch, **not pushed**. Review it, then push yourself:
```
Release ready on local `production` (not pushed).
Review, then push yourself:
  git push origin production
After pushing, the release branch can be deleted:
  git branch -d release/production-4521
```

**Example plan:**
```
Release #4521 → production (from dev)

Commits (oldest first):
- a1b2c3d [FIX] #4521 | ak_sale_approval_custom[18.0.1.4.2]: Re-check approval when the discount changes
- d4e5f6a [FIX] #4521 | ak_sale_approval_custom[18.0.1.4.2]: Keep the approval when only the delivery date changes

Files (5): models/sale_order.py, views/sale_order_views.xml, data/approval_rule_data.xml, __manifest__.py, security/ir.model.access.csv

Other dev commits touching these files (not included):
- 9f8e7d6 [IMP] #4498 | ...: Approval levels  → touches models/sale_order.py

1. Release these commits  2. Also include the others  3. Adjust  4. Stop
```

**Tip:** release works best when every commit carries its task ID, so always use `/aktiv-git-commit` with the task number.

#### /aktiv-pms-timesheet

Turns a day's work into timesheet entries: one per feature, grouped by project with its path, written for a reviewer. It looks at every Claude Code and Codex session on your machine, your commits in every repository, your browser history and the files you saved that day.

**Use it:** at the end of the day, or later for a past day.

**How to call it:** `/aktiv-pms-timesheet`, `/aktiv-pms-timesheet today`, `/aktiv-pms-timesheet yesterday`, `/aktiv-pms-timesheet 13th october`, `/aktiv-pms-timesheet 20th November`. Web chats and browser history are always included.

**What happens:**
1. It checks your project drives are mounted (e.g. the backup drive) and asks you to mount any that aren't.
2. It reads every Claude Code and Codex session on this machine, in every project, for that day.
3. It reads the day's browser history (Chrome, Brave, Chromium, Firefox) for work signals: tasks opened or created in the project management system, Odoo.sh, client instances, calendar edits, and claude.ai and ChatGPT chat titles. Personal browsing is ignored and never listed.
4. It checks files you saved that day (Desktop, Downloads, Documents, Screenshots), such as screen recordings or exported documents.
5. If your terminal history has timestamps, it lists the day's connections to other machines (SSH, file copies, remote databases, VPN) by time and host name only, never the full command, since history can hold passwords. To turn timestamps on, add `export HISTTIMEFORMAT='%F %T '` to `~/.bashrc` (and raise `HISTSIZE` / `HISTFILESIZE`, e.g. to 50000, to keep months of history). It only works for days after the change.
6. It reads your commits for that day in every git repository under your home folder and on mounted drives, across all branches, and uses the task ID and name from the commit footers. Work with no commit (testing, investigation, releases, data loading) is added too. It never invents work.
7. If there are no sessions or commits that day, it shows what it found as a time / activity / project table and asks you what the work was.
8. It groups entries by project, then several commits for one feature into one entry, built from the commit's Expected Behaviour. Say `only for <project>` to limit it.
9. If you paste a screenshot of what you have already logged, it produces only the missing entries.
10. It shows the entries with commit IDs and a `Path:` line, so you can check them and see which project each belongs to, and offers to save `~/Desktop/timesheet_<YYYY-MM-DD>.txt` as plain text without commit IDs.

**Example (saved file):**
```
13 October 2026

ak_sale_approval_custom - Task #4521, Sale approval fixes
Path: /home/odoo/projects/sale_approval

1. Re-checked approval when the discount changes:
Raising the discount above the team limit on an approved quotation now sends it back to the sales manager for approval. Tested on S00046 to S00049.

2. Investigated pricing difference on SO0052:
Traced the difference to an outdated price list on the customer; no code change needed.
```

---

### Discovery and specs

#### /aktiv-project-scope-analysis

Reads what the client sent (SOW or RFQ spreadsheets, requirement documents, wireframes, brand PDFs, email threads) and works out, for every requirement, whether Odoo already does it, an app covers it, it must be built, or it cannot be done as written. Verdicts are proved against the Odoo source for the target version and apps.odoo.com, never from memory.

**Use it:** in pre-sales, at the start of a new build, or when a change request comes in.

**It asks** five things before opening anything:
1. The input files, and whether only part is in scope ("only sheet 17").
2. Version, edition and hosting (Online, Odoo.sh, on-premise). All three change the verdicts.
3. Stage: pre-sales, new build or change request.
4. Whether it's an existing project. If so, give it the module context file that `/aktiv-project-doc` maintains, so things already delivered show as in scope instead of as gaps.
5. Where to write the output, and whether it's for the team, the client or both.

**Every requirement gets one verdict:** Standard · Config · App · Custom · Not feasible as specified · Unclear. Each one comes with evidence: a module name, `file.py:line`, an app URL with price and version, or the constraint that blocks it.

**You get:**
- `<name>_gap_analysis.docx`: the written analysis, with the markdown draft kept alongside for the next round
- `<name>_requirements.xlsx`: one row per requirement, colour-coded by verdict, with a summary tab
- a numbered question list for the client, blocking questions first, ready to paste into an email (or hand to `/aktiv-client-query`)

It doesn't estimate hours (only S / M / L / XL bands) and doesn't design the solution.

#### /aktiv-project-user-story

Writes a user story as a `.docx` in the Aktiv format: Poppins font, navy headings, maroon feature headings, field tables with a Type column, and screenshots annotated with red arrows.

**Use it:** when a customization is agreed and needs a story document, e.g. "write US-05 for the international invoice", or to turn a client spec or PDF into a story.

**What happens:**
1. **It asks first.** It collects every open question (scope, screen layout, field types, what can be reused, what is deferred) and doesn't start until they're answered. It also checks standard Odoo and our modules, so the story reuses existing fields instead of duplicating them.
2. **It writes the story only.** It never builds the feature to get a screenshot. Screenshots come from standard Odoo, from a project that already has the customization, or are left as placeholders.
3. **It builds the document** with the bundled builder, so every story looks the same.

**Document structure:**
```
User Story 5: International Invoice
1. Business Requirements      context, need, value
2. Functional Specifications  Modules Impacted, then per feature 2.x:
                              Description · UI Elements (field table + annotated screenshot) · Behavior
3. Success Criteria           testable bullets per feature
4. Change Log                 1.0 | Original user story drafted and finalized.
```

**You get:** `user_stories/US-05_International_Invoice.docx` in the project (extra stories: `Extra-US05_...`), opened again after saving to check it.

Stories are written only for customizations, never for standard or configuration features.

---

### Odoo Online

#### /aktiv-studio-module

Builds or extends a module for **Odoo Online (SaaS)**, where custom Python can't run and modules are installed through Apps → Import Module. The module is data only: Studio-style models and fields, backend screens, website pages, access rules, scheduled jobs and server actions in sandboxed code, translations and styling.

**Use it:** when the client is on Odoo Online. On Odoo.sh or self-hosted it stops and tells you to write a normal Python module instead.

**It asks:**
1. Module directory and technical name.
2. Odoo Online or Odoo.sh / self-hosted, and the version.
3. What the module needs. You pick from a list: new models, fields on existing models, backend screens, a new website page, changes to existing pages, access rights, scheduled job, button logic, translations, styling.
4. The prefix for custom fields, e.g. `x_ex_`.
5. For website pages: who edits the text after go-live. This decides whether the page keeps taking module updates or freezes after the client's first edit, so it is never guessed.
6. Languages, if translations were picked.

**You get:** a file plan in the correct load order to approve, then the module. It checks against a list of platform traps that fail silently, then gives you a verification checklist, the zip command and notes for the client.

---

### Talking to the client

#### /aktiv-client-query

Drafts one message to the client asking for the information or decisions that are holding work up. It is written for someone who doesn't use Odoo.

**Use it:** when you're blocked on the client, or had to assume something they should confirm.

**How to call it:** `/aktiv-client-query` (uses the open questions from this session) or `/aktiv-client-query fonts and photography` (one topic).

**What happens:**
1. It collects open questions from what you named, from the session, and from project notes.
2. It drops anything we can answer ourselves by checking the code, database or site first.
3. It flags questions already asked ("asked on 3 Oct, no reply yet") instead of asking again.
4. More than five questions? It groups them by topic and asks which group to send.
5. It asks who the message is for and what must not go in.
6. It shows the draft, ready to paste, and offers to save `~/Desktop/query_<YYYY-MM-DD>_<topic>.txt`.

**Example:**
```
Subject: Fonts and photos for the homepage

We are finishing the homepage design and need two decisions to complete it this week.

1. Which font should we use for headings?
   Why we need it: all page titles use it.
   If we do not hear back: we will use Poppins, which matches your logo.
   Options: Poppins, Montserrat or Lato.

2. Do you have your own product photos, or should we use stock images?
   Why we need it: this is a blocker for the product section.
   If we do not hear back: we will use stock images and swap them later.

We will finish the homepage once we have these; an answer by Thursday keeps us on schedule.
```

Every question has a recommended default, so silence doesn't stop the work. No field names, internal URLs, credentials, staff names, or mentions of source code, branches or deployments go in.

#### /aktiv-client-mom

Turns your call notes or a meeting transcript into a customer-ready Minutes of Meeting, as a Word file in the Aktiv template. A bundled script builds the document, so every MOM looks the same.

**Use it:** after a client call, before sending the minutes.

**What to give it:** notes, bullets or a transcript (Meet, Zoom, Teams, Otter, Fireflies, `.txt` / `.vtt` / `.srt` / `.docx`). If a meetings tool is connected, it can pull the call's transcript itself. It can't listen to audio or video. You can also attach an earlier MOM as a template.

**It asks:** only what it can't find in your notes (client, date, attendees), then where to save (Enter = `~/Desktop/MOM_<Client>_<DDMonYYYY>.docx`) and the logo file for the header.

**You get:** an A4 .docx with Meeting Details, Agenda, Discussion Summary (numbered topics, short outcome bullets), Decisions Made and Open Points (only when there is content), an Action Items table (Task | Owner, plus Due Date when any exist) and Next Meeting. In the chat it lists every `[TBC]` item and assumption, so none of them goes into the document, and it can add a two-line cover note.

**Rules it follows:** never invents an owner, date or decision (those become `[TBC]`); leaves out internal chatter, pricing and opinions about the client; plain language with no technical names; no em dashes. Ask for changes in plain words ("add a decision: ...") and it rebuilds the file.

**Example:**
```
You:    /aktiv-client-mom
        Client: Example Trading Ltd (Anna), today, Google Meet
        Attendees: Anna, Ravi, Meera
        - Anna happy with approval flow demo
        - go live with main warehouse first
        - Ravi to send estimate for multi-level approval by Friday
        - Meera to set up test database
        - next call Tue 3 PM
Claude: Save the MOM as ~/Desktop/MOM_ExampleTrading_28Oct2026.docx? (Enter for yes)
You:    (Enter)
Claude: Saved. TBC: due date for the test database. Assumed the next call is Tuesday, 3 November 2026, 3:00 PM.
```

---

## A day with the skills

```
09:00  /aktiv-project-scope-analysis    → client's new SOW tab scored against what is built; 4 questions found
09:30  /aktiv-project-start             → load ak_sale_approval_custom, feature "discount rule", core ak_sale_approval as reference
09:35  /aktiv-project-dev approved quotations can be confirmed after the discount is raised
                                        → 2 questions, diagnosis, fix
10:30  /aktiv-client-mom                → minutes of the morning client call, saved as .docx
11:00  /aktiv-client-query discount limit scope
                                        → message asking whether the limit applies per line or to the order total, sent to client
11:10  /aktiv-project-doc               → context file updated for the new behaviour
11:15  /aktiv-git-commit                → [FIX] message with Current / Expected Behaviour
11:30  /aktiv-git-release               → #4521 released dev → staging, every task file verified against dev
14:00  /aktiv-market-research           → "how do other ERPs handle multi-level sales approvals?"
15:00  /aktiv-project-dev multi-level approval, flow only
                                        → multi-level approval mapped as a user journey
16:00  /aktiv-project-user-story        → US-06 Multi-level Approval written for client sign-off
18:00  /aktiv-pms-timesheet today       → entries for the day, saved to Desktop
```

---

## Skill names

Every skill is named `aktiv-<area>-<skill>`, so typing `/aktiv` lists them all and the area tells you what it's about:

| Area | Covers | Skills |
|---|---|---|
| `project` | the module or project you're working on | `start`, `scaffold`, `dev`, `doc`, `scope-analysis`, `user-story` |
| `market` | what other products do | `research` |
| `module` | one module against another version or its core | `sync`, `migrate`, `compatible` |
| `db` | a whole Odoo database | `migrate` |
| `studio` | Odoo Online data-only modules | `module` |
| `git` | version control | `commit`, `release` |
| `pms` | project management system | `timesheet` |
| `client` | messages and documents for the client | `query`, `mom` |

Earlier names (`/start`, `/doc`, `/commit` ...) and the retired `/aktiv-guide` and `/aktiv-feature-flow` were removed. The install deletes their old links automatically on the next pull.

---

## Contributing a skill

Each skill is a folder in `skills/` with a `SKILL.md`, plus optional `references/` (detail loaded only when needed) and `scripts/` or `assets/` (helpers the skill runs). `install.sh` links each folder into `~/.claude/skills/` (and `~/.codex/skills/`), so edits to an existing skill take effect right away for anyone who installed from the repo.

```
skills/aktiv-<area>-<skill>/
  SKILL.md          frontmatter (name, description) + instructions
  references/       optional
  scripts/          optional
```

To add a skill:

1. Create `skills/aktiv-<area>-<skill>/SKILL.md`. Start with frontmatter: `name` (same as the folder) and `description` (one sentence on what it does and when to use it; agents show it in the list and use it to decide when the skill applies). Write steps any agent can follow, without one agent's tool names. Follow the conventions in [`CLAUDE.md`](CLAUDE.md).
2. Add it to [Which skill when](#which-skill-when), [Skill names](#skill-names) and Contents, and write its section in the [Skill manual](#skill-manual): what it does, when to use it, what it asks, an example and what you get.
3. Run `./install.sh`, restart your agent and try it.
4. Commit with `/aktiv-git-commit` and push. The team gets it on their next `git pull`.

When you change how an existing skill behaves, update its manual section in this README in the same commit.
