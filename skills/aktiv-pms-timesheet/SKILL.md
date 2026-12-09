---
name: aktiv-pms-timesheet
description: "Generate timesheet entries for a given day from every AI coding session on this machine (Claude Code and Codex), the user's commits in every repository, browser history and the day's files. One entry per feature, grouped by project with its path, written for a reviewer, not a developer."
---

Generate timesheet entries for a given day from the user's git commits and every AI coding session on this machine (Claude Code and Codex), across all projects. One entry per feature, grouped by project with its path, written for a reviewer, not a developer.

## Steps

1. Read the date from the arguments (e.g. `13th october`, `2026-10-13`, `today`). If none is given, use today. Resolve it to `YYYY-MM-DD`.

2. If the user shares a screenshot or list of entries already logged for that day, read it first. Only produce the entries that are still missing, and say which existing entry matches which commit.

3. Check that every drive with project code is mounted (e.g. `ls /media/<user>`). If one is not, say so and ask the user to mount it before going on; work done there is otherwise missed.

4. Find every project worked on that day from the AI coding sessions, not only the current one. Read every source that exists; skip the ones that don't:
   - Claude Code: transcripts under `~/.claude/projects/*/*.jsonl`. Each line has a `timestamp` and `cwd`; the user's requests are `type: "user"` lines.
   - Codex: transcripts under `~/.codex/sessions/<YYYY>/<MM>/<DD>/rollout-*.jsonl` (folders are by local start date, so also check the day before for sessions that ran past midnight). The first line (`type: "session_meta"`) gives the `cwd`; the user's requests are `event_msg` lines with `payload.type: "user_message"`; commands run are `exec_command_end` events. Session titles are in `~/.codex/session_index.jsonl`.
   - Timestamps are UTC in both: convert the day's local bounds to UTC before filtering (e.g. IST day `2026-11-24` = `2026-11-23T18:30Z` to `2026-11-24T18:30Z`).
   - For each session with activity in that window, note its working directory, the user's requests and what was done (edits, commits, tests, releases, analysis). Skip sessions with only timesheet runs.

5. Read the browser history for the day, every time (Chrome, Brave, Chromium under `~/.config/*/History`, Firefox `~/.mozilla/firefox/*/places.sqlite`). Copy each database to a temporary folder before opening it, since the browser locks it. Convert times to local time (Chromium-based: microseconds since 1601; Firefox: microseconds since 1970).
   - Keep work signals: project management tasks opened or created (task number and name), Odoo.sh builds and branches, client Odoo instances, calendar events edited, claude.ai and chatgpt.com chats (titles only, never their contents), documentation looked up for a project.
   - Drop noise and anything personal: searches, mail inbox, social media, news, shopping, entertainment. Report only what maps to work.

6. Check the day's files: `find ~/Desktop ~/Downloads ~/Documents ~/Pictures/Screenshots -newermt '<date> 00:00' ! -newermt '<date+1> 00:00'`. Screen recordings, downloaded packages, exported documents and screenshots show work with no commit. Look at screenshots when their names alone do not tell what they show.

7. Read the terminal history for the day's connections (`~/.bash_history`, or `~/.zsh_history` / fish history). Bash writes a `#<epoch>` line before each command only when `HISTTIMEFORMAT` is set; without timestamps, skip this step and say once that history is not dated (setting `export HISTTIMEFORMAT='%F %T '` in `~/.bashrc` fixes it from then on).
   - Keep connections to other machines: `ssh`, `scp`, `sftp`, `rsync`, `mosh`, `psql -h` / database clients, and VPN commands (`openvpn`, `wg-quick`, `openconnect`, `nmcli connection up`, `tailscale`). Also check the system journal for VPN connects and disconnects (`journalctl -u NetworkManager --since <date> --until <date+1> | grep -i vpn`), if readable.
   - Report only the time and the host or VPN name, matched to a project through `~/.ssh/config` aliases or the host name (e.g. an Odoo.sh build host). Never show or quote the full command: history often contains passwords and tokens.

8. Collect the day's commits by the user in every repository: the ones found in step 4, the current one, and every other git repository under the home folder and the mounted project drives (`find <roots> -maxdepth 6 -name .git`, skipping Odoo source trees):
   ```
   git -C <repo> log --all --author='<git user.name>' --since='<date> 00:00' --until='<date> 23:59' --reverse --format='=== %h %ad%n%s%n%b' --date=format:'%H:%M'
   ```
   - Drop the `Task #...` footer and attribution lines from the bodies.
   - When a body has `Current Behaviour:` / `Expected Behaviour:` sections, build the entry from `Expected Behaviour` (what users can do now); use `Current Behaviour` only to make a fix entry clear.
   - Read the task ID and task name from the commit footers (`Task #<id>, <name>`).
   - Also check `git log --all --since='<date>'` for reverts of the user's commits by others. The work still counts on the day it was done; mention the revert in a short note after the entries.

9. Add work from the sessions, browser, files and terminal connections that has no commit (testing, investigation, releases, reports, data loading, reviews, meetings). Only include work that actually happened; never invent entries. If the user limits the request to one project ("only for Trojan"), keep only that project.

10. Group by project, then by feature inside each project. Several commits for one feature (fix-ups, follow-ups, both modules) become one entry. Keep projects and entries in the order the work was done. Number entries across the whole day.

11. If there are no sessions and no commits for the day, do not invent entries. Show what was found as a table and ask what the work was:
   ```
   | Time | Activity | Likely project |
   |---|---|---|
   | 09:15 | Created task #6295 "WhatsApp configuration" in the project management system | Sale approval |
   ```
   Then: mount the drive, or tell me in a line what you worked on, and I'll write the entries.

12. Present the entries (format below), with the commit IDs in brackets after each title so the user can cross-check, and the path under each title so the user can tell which project it belongs to.

13. Offer to save them as a txt file on the Desktop. When saving, write `~/Desktop/timesheet_<YYYY-MM-DD>.txt` without the commit IDs and without markdown (plain numbered titles, no `**` or `>`), keeping the project headings and paths.

## Entry Format

**In the chat:**
```
## Project <n>: <Project name>, <short context>, Task #<id>
Repo: `<repo path>`, branch `<branch>`

**1. <Short title>** (`<hash>`, `<hash>`)
- Path: `<module or folder path>`
> <What the user or system can now do, 1 to 4 sentences.>
```

**In the txt file:**
```
<D Month YYYY>

<Project name> - Task #<id>, <Task Name>
Path: <repo path>

1. <Short title>:
<Description.>

2. <Short title>:
<Description, with bullets if the feature has several distinct parts:>
- <part>
- <part>
```

## Writing Rules

- **Title:** past tense, functional, short (e.g. "Added an Archive option for approval rules", "Kept order line taxes when duplicating a quotation").
- **Description:** describe the outcome in plain language, what users see or can do now. Use bullets only when one feature has several distinct parts.
- **No technical detail:** no method, field, model, file or variable names, no code.
- **References are fine:** record names used to reproduce or test (e.g. `S00045`, `INV/2026/0095`, `SO0052`) and testing scope ("Tested several cases on S00046 to S00049").
- **Testing and investigation work** gets its own entry: what was tested or analysed and what was found or fixed.
- **Never use em dashes (`—`).** Use `:` or `-`.
- No commit IDs, versions or branch names inside the description text. Paths go on their own `Path:` line, never in the description.
- **Privacy:** browser history, files and terminal history are read only to find work. Never list personal browsing, mail subjects, private files, or any command line (only host names and times) in the entries or the chat.
- Keep it short for simple changes; explain each behavior for larger features. Quality over brevity.
