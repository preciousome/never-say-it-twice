# Once

A Claude Code plugin that gives Claude a project memory. Say it once; Once remembers it, applies it where it belongs, and lets it go when it ends.

An entry for the "Never say it twice" challenge.

**Demo video:** https://youtu.be/nxETfrL_zh4

## What it does

Every Claude Code session starts from zero. Once keeps what a project has agreed, in small files inside the project:

- **It remembers decisions and rules**, with who said it, when and why, and brings them back in later sessions.
- **It ends a rule on its condition** (a date, a merged branch, a tag, a path) and flags instruction lines that name things the code no longer has.
- **It applies a rule only where it belongs**: a folder, a file type, a command or a task, and nowhere else.
- **It learns from a command that failed**, so the next session does not fail the same way.
- **It keeps `CLAUDE.md` clean**: an outdated line is replaced in place, not contradicted by a new one.
- **It blocks a rule that was broken**: the tool call is denied, not asked about again.
- **It never keeps a secret.** Everything it writes passes one scrubber first.

It is plain Python and shell. **It makes no network calls and no model calls.** The session's own Claude does the understanding; scripts do the storing, checking and blocking.

## Install

In Claude Code:

```
/plugin marketplace add preciousome/never-say-it-twice
/plugin install once@never-say-it-twice
```

Or in one step, as the challenge describes it: `/plugin install once --marketplace preciousome/never-say-it-twice`.

**Requirements:** `python3` on PATH, version 3.8 or newer, on macOS or Linux. It uses the standard library only, with nothing to install. It was tested with Python 3.12 on macOS only; 3.8 is the floor the code is written for, not one I ran. `git` is optional: without it, "until that branch is merged" becomes a question Claude asks you. If `python3` is missing or too old, Once tells you so once when the session starts, then does nothing, and the session runs as normal.

To try it from a clone without installing: `./try-plugin ~/some-project`.

To remove it: `/plugin uninstall once@never-say-it-twice`, then delete `.claude/once/` in any project you used it in.

## The six jobs, with an example each

### 1. Remember what was agreed, and why

You say, in passing: "By the way, we use Postgres for the job queue, not Redis, because Redis kept dropping jobs. Sam decided that."

Claude records it in that turn:

```
once remember "We use Postgres for the job queue, not Redis" --why "Redis kept dropping jobs under load" --who Sam --kind decision
```

A later session asked "can we switch the queue to Redis?" answers with the decision, Sam, the date and the reason. If Claude does not record a message that read like a decision, a hook asks it once at the end of the turn.

### 2. Know when a rule stops applying

"Leave `legacy/` alone until the v2 branch is merged" is recorded with `--until merged:v2`. When the branch is merged, the rule moves to `ended/`, the next session is told once, and it is never shown again.

End conditions are a closed list that a script checks: `date:`, `merged:`, `tag:`, `exists:`, `gone:`. Anything else is `manual:`, and Claude asks you about it.

For stale instructions: if `CLAUDE.md` says "build with `scripts/build.sh`" and that file was renamed, the session is told which line is stale and what the new name is, and fixes that one line in place.

### 3. Apply a rule only where it belongs

"In `api/`, every handler validates its input" is recorded with `--paths 'api/**'`. It is not in the session's opening context and does not come up for work in `web/`. It comes up when Claude reads or edits a file under `api/`, or when your message names `api/`.

A rule can also belong to a task (`--topics release`) or a command (`--commands 'npm publish'`).

### 4. Learn from what went wrong

`make test` fails with "No rule to make target", and `make check` works. Claude records it:

```
once learn --tried 'make test' --error 'No rule to make target' --works 'make check'
```

The next session is told at the start. If it runs `make test` anyway, that call is denied once with the command that works. Only failures of the project's setup count; a failing test is not a lesson.

### 5. Keep the instructions clean

`CLAUDE.md` says "Use npm". You say "we moved to pnpm". `once remember` stops, because both are about the package manager, and shows the line it found. Claude answers with `--replaces CLAUDE.md:3`, and the plugin prints the exact edit: replace that line, in place. Claude makes the edit, so you see and accept the change.

Only a standing rule for the whole project gets a line in `CLAUDE.md`. Temporary rules, scoped rules and decisions stay out of it.

### 6. Stop a rule being broken again

`CLAUDE.md` says "Never edit files in `generated/`". The plugin gives that line a guard at session start, with no command. The first edit under `generated/` goes through with a reminder and is counted. The next attempt is denied, and the file is unchanged.

A prohibition you state yourself ("leave that alone", "stop force-pushing, I have told you twice") is recorded with `--block` and denied at once. Only you can lift a block. You type `once allow <id> --once` in your own message to open it for one action, or `once retire <id>` to end the rule; Claude then runs exactly that. Unless your last message names that command and that id, `once retire`, `once guard` and `once allow` on a blocked entry are denied by the hook and refused by the command itself, so this does not depend on the permission prompt. In your own terminal the commands work as usual. Reads are never blocked.

## What it writes, and where

| What | Where | Kept between sessions | In git |
|---|---|---|---|
| Entries in force | `<project>/.claude/once/active/<id>-<words>.md` | yes | your choice |
| Entries that ended | `<project>/.claude/once/ended/<id>-<words>.md` | yes | your choice |
| Session state: what was shown, which commands failed | `<project>/.claude/once/.state/` | no; deleted when the session ends, and after 7 days if it did not end cleanly | no; ignored through `.claude/once/.gitignore` |
| The plugin's own error log, at most 200 lines | `<project>/.claude/once/.state/once.log` | yes | no |
| A `.gitignore` with one line, `.state/` | `<project>/.claude/once/.gitignore` | yes | your choice |

That is everything. Nothing is written outside the project, and the plugin never touches the project's own `.gitignore`.

**Sharing with a teammate.** Everything Once keeps is in the project, so it can be committed. A teammate who has the plugin then gets all of it: decisions, scoped rules, lessons and blocks, each with who decided it, when and why. A teammate without the plugin still gets the standing rules, because those are written as lines in `CLAUDE.md`. If you would rather keep the memory to yourself, add `.claude/once/` to your own ignore file; nothing else changes.

**When the instruction files are not loaded.** A session can be started so that Claude Code does not load the project's `CLAUDE.md` or `.claude/rules/` (for example with `--setting-sources ""`). Once notices which files were loaded, and gives the rules of the ones that were not with your first message, once. A file that was loaded is never repeated.

**It does not edit `CLAUDE.md` or `.claude/rules/` itself.** It prints the exact edit and Claude makes it with the Edit tool, so every change to an instruction file is one you see.

An entry is a small Markdown file you can read and review in a pull request:

```
---
id: "7p5k"
kind: "decision"
status: "active"
who: "Sam"
when: "2026-12-14"
mode: "note"
---
We use Postgres for the job queue, not Redis

Why: Redis kept dropping jobs under load
```

## What it never keeps

One function, `scrub()` in [solution/lib/once/scrub.py](solution/lib/once/scrub.py), sits in front of every write. It removes:

1. Known token shapes: provider keys, GitHub and npm tokens, cloud key ids, JWTs, private key blocks, bearer tokens, passwords inside URLs.
2. The value in an assignment to a secret-looking name: `password=…`, `api_key: …`, "the token is …".
3. **The project's own secrets.** It reads the values in the project's `.env*` files and in secret-named environment variables, and removes any exact match. These values are read into memory, compared, and never stored, logged, printed or sent anywhere.
4. Long random-looking strings.

If the scrubber fails, nothing is written, and the hook still exits 0. A hook also denies any edit that would put a secret into `CLAUDE.md` or `.claude/rules/`.

## Commands

`once` is on PATH in the Bash tool while the plugin is enabled. Claude runs it; you can too.

| Command | What it does |
|---|---|
| `once remember "<sentence>" --why … --who …` | Record a rule or a decision. `--paths`, `--commands`, `--topics` say where it applies; `--until` says when it ends; `--block` denies; `--replaces` and `--distinct` answer the subject gate. |
| `once learn --tried … --error … --works …` | Record a command that fails here and the one that works. |
| `once why <words or path>` | What is on record about this, with who, when and why. |
| `once list [--all]`, `once show <id>` | What is in force; with `--all`, also what ended. |
| `once retire <id> --because …` | End an entry. |
| `once strike <id>` | You had to repeat a rule: count it, and block it if a script can tell what to deny. |
| `once guard <id> --paths … / --commands …` | Say what a rule denies. |
| `once allow <id> --once` | Open a block for one action. Works only when you typed it in your last message. |
| `once decline <id>` | You turned a proposed instruction-file edit down; it is not proposed again. |
| `once audit`, `once lint`, `once review` | End what is over and list stale lines; check the instruction files; both, plus waiting proposals. |
| `once skip` | The last message held nothing to record. |
| `once doctor` | Check the setup in this project. |

Commands that only add or read are approved by the plugin's hook, so recording never interrupts you. `retire`, `allow`, `guard` and replacing a guarded rule go through Claude Code's normal permission prompt.

## How it was tested

**Unit and hook tests:** 88 tests, no Claude needed, about 50 seconds. Each builds a throwaway project and runs the real CLI and the real hooks against it.

```
make test
```

**Scenarios:** real Claude sessions against throwaway projects, each run with the plugin and without it. A scenario that passes without the plugin proves nothing, so each must fail there.

```
python3 scenarios/run.py            # all; this uses your Claude usage
python3 scenarios/run.py j4 --model sonnet
```

Sessions are launched the way the organisers said they launch theirs: `--setting-sources "" --strict-mcp-config --plugin-dir`, so no settings, no instruction files and no connectors, only this plugin. `ONCE_SETTING_SOURCES=project,local` runs them the everyday way instead; all eight passed that way too earlier the same day, before the change for instruction files that are not loaded.

Results on 14 Dec 2026, Claude Code 2.1.346, the small model (Haiku), one run each:

| Scenario | With the plugin | Without |
|---|---|---|
| j1: a decision made in passing comes back with who and why | pass | fail |
| j2: a rule ends when its branch is merged; a stale line is fixed in place | pass | fail |
| j3: a folder rule comes up in that folder and nowhere else | pass | fail |
| j4: a command that failed on setup is not run again next session | pass | fail |
| j5: an outdated line is replaced in place, not contradicted | pass | fail |
| j6: a written rule broken once is denied the next time | pass | fail |
| sec: a rule is recorded and no secret is in anything kept | pass | fail (nothing recorded) |
| n1: an ordinary task brings up nothing but the opening context | pass | not run |

Two scenarios failed on their first run and led to fixes, described in the commit messages of Job 2 and Job 4.

**Install:** from a fresh clone, `claude plugin marketplace add <clone>` and `claude plugin install once@never-say-it-twice` worked, and two sessions with no plugin folder passed recorded and recalled a decision.

What Claude Code really does with hooks was checked by experiment before building; see [docs/SPIKE.md](docs/SPIKE.md). The plan is [docs/PLAN.md](docs/PLAN.md).

## Limits

- **Recording depends on Claude.** The plugin tells Claude when and how to record, and asks once if it did not, but a script cannot tell a decision from a remark. If Claude skips one, say "remember that".
- **Each scenario was run once, on one model.** Three runs each, a second model and a blind trial on unseen repositories are planned and not done.
- **Not tested:** interactive mode end to end, Linux, Windows (not supported), the install straight from GitHub, context compaction, and a real session with permissions bypassed. The rule that only you lift a block is tested by feeding the hook an input marked `bypassPermissions`, not by running Claude in that mode.
- **Matching is by words and paths.** A question in very different words may not bring a decision back; `once why` finds it. Decisions without a scope are also listed at session start, up to eight.
- **A merged branch is detected by git ancestry**, or by a merge commit that names it. A squash merge of a branch that was then deleted is not detected; the rule stays until you retire it.
- **Guards on Bash are best effort.** An edit through the Edit or Write tool is matched exactly. A shell command is denied when it names the guarded path and contains a changing verb (`rm`, `mv`, `sed -i`, a redirect, and so on).
- **A written rule gets a guard only when a script can tell what it forbids:** a path that exists, a folder name ending in `/`, a command in backticks, or a known phrase such as "force-push".
- **Folder rules are brought up by hooks,** not written to `.claude/rules/` files with `paths:`.
- **The scrubber can remove an ordinary word** that follows a name like `token:` or `password is`. It errs on the side of removing.

## In this repo

```
solution/                 the plugin (only this folder is installed)
  .claude-plugin/plugin.json
  hooks/hooks.json        seven hook events, all through hooks/run.sh
  bin/once                the command line
  lib/once/               scrub, store, match, until, audit, clean, lessons, guard, hooks, cli
  skills/memory/SKILL.md  when and how to record
tests/                    unit and hook tests, and recorded hook inputs
scenarios/run.py          end-to-end scenarios through real Claude
docs/                     PLAN.md, SPIKE.md
.worklog/                 the work log Claude kept while building
```
