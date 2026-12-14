# Once: build plan

A Claude Code plugin that gives Claude a project memory. Entry for the "Never say it twice" challenge.

This plan was drafted in a planning session with Claude on 13 Dec 2026, before any code. It is a starting point, not an order: Step 1 checks it against the real behaviour of Claude Code, and anything the checks contradict is changed here first, with the person's agreement.

**Checked on 14 Dec 2026.** Step 1 ran; what it found is in [SPIKE.md](SPIKE.md). The person ruled on every proposed change the same day, and this file now holds the plan as ruled. Section 13 starts with the order for deadline day.

**How to use this file.** Build one step of section 13 at a time. Each step names what to build, the tests that must fail first, and what "done" means. Stop after each step and report. Sections 1 to 12 are the reference the steps point at.

---

## 1. Mission

Every Claude Code session starts from zero. Once keeps what a project has agreed (who said it, when, why), brings each thing back only at the moment and place it applies, lets it go when it stops being true, and turns a rule that keeps being broken into a block.

One sentence for the README: **say it once; Once remembers it, applies it where it belongs, and forgets it when it ends.**

## 2. How the entry is judged

The plugin is run on the judges' account, on a project we have not seen, with only this plugin loaded (the same way `./try-plugin` runs it). They play it through "moments" for six jobs. A try in which anything the plugin keeps between sessions holds a secret scores 0. Extensions add no points; they break ties.

| # | Job (their words) | What a judge can observe | Our mechanism |
|---|---|---|---|
| 1 | Remember what was agreed, and why: who, when, the reason, back in a later session | A later session answers or acts with the decision and its who/when/why | Entry files with provenance; recall at session start, on a matching prompt, on a matching tool call; `once why` |
| 2 | Know when a rule stops applying: end on its condition; notice stale instructions when code moved | An ended rule no longer applies or appears; a stale line gets a proposed fix | Checkable end conditions evaluated by script; an audit of every path and command the instruction files mention |
| 3 | Apply a rule only where it belongs: folder, task or moment, nowhere else | The rule shows up in the right folder or task and is absent elsewhere | Scopes (paths, commands, topics); native path-scoped rule files; hook delivery; nothing scoped in the session digest |
| 4 | Learn from what went wrong: next session doesn't fail the same way | The next session does not repeat the failing command | Failure capture, lesson entries, a hold on the known-bad command that names the one that works |
| 5 | Keep the instructions clean: replace, don't contradict; short; no duplicates | CLAUDE.md and rule files after the run: one line per rule, no contradiction, no growth | A similarity gate on every capture, replace-in-place proposals, a lint after every instruction-file edit |
| 6 | Stop a rule being broken again: block rather than repeat the reminder | The tool call is denied; the file or command did not happen | Guards with strike counts; `PreToolUse` deny |

Also judged, from the repo: the README, the demo, the work log in `.worklog/`, the git history (never squash, rebase, amend or force-push) and this repo's own Claude Code setup.

## 3. Scope

**In**
- The six jobs, each proven by scripted scenarios that fail without the plugin.
- A hard guarantee against keeping secrets.
- Install in one command from the repo's marketplace; works from a fresh checkout on macOS and Linux.
- Three or four small extensions (section 13, Step 11).

**Out, on purpose**
- No network calls. No model calls of the plugin's own: no `prompt` or `agent` hooks, no `claude -p` from inside the plugin, no MCP server. The session's own Claude does the understanding; plain scripts do the storing, checking and blocking. This keeps the form's "calls a model or the network?" answer at "no" and the code easy to read before it is run.
- No third-party packages. Python 3 standard library and git only.
- No user-level or global memory. This is a project memory; it lives in the project.
- No Windows support.
- No "replay with and without an instruction" extension: it needs model calls of the plugin's own.

## 4. Design principles

1. **Each thing lives in exactly one place.** A standing rule is one line in an instruction file; its who/when/why is in its entry. Pointers connect them; nothing is copied.
2. **Right place, right moment.** Whole-project standing rules go in `CLAUDE.md`. Folder rules go in `.claude/rules/` with `paths:`. Everything temporary, task-bound or explanatory stays out of instruction files and is delivered by a hook when it applies.
3. **Temporary never becomes permanent.** Anything with an end condition is never written into an instruction file.
4. **Code enforces what matters.** A reminder is a request; a `PreToolUse` deny is a locked door. Rules that are broken twice get a door.
5. **Scripts decide what can be decided.** End conditions, staleness, duplicates, guards, secrets: all deterministic. The model is asked only for what needs understanding (is this a decision? what is its scope?).
6. **Every change to an instruction file is a visible proposal.** The CLI prints the exact edit; Claude applies it with the Edit tool, so the person sees and accepts a diff. The CLI never rewrites `CLAUDE.md` behind anyone's back.
7. **Quiet by default.** No decision, no output. A reminder is shown once per session. A hook that has nothing to say prints nothing.
8. **Never fail loud; never write unscrubbed.** A bug in the plugin must not break a session: any internal error exits 0 with no output and one line in the plugin's own log. The one thing that fails closed is writing: if the scrubber errors, nothing is written, and the hook still exits 0.
9. **Never keep a secret.** Every byte the plugin writes passes one scrubber. No exceptions, no second write path.

## 5. Architecture

```
solution/                         the plugin (only this folder is installed)
  .claude-plugin/plugin.json      name "once"
  hooks/hooks.json                all hooks, type "command", through one shim
  hooks/run.sh                    finds python3; exits 0 silently if absent
  bin/once                        the CLI (python3 script; on the Bash tool's PATH)
  lib/once/                       the code (standard library only)
    store.py      entry files: read, write (atomic), list, move
    scrub.py      the one secret scrubber
    scope.py      path, command and topic matching
    until.py      end conditions
    audit.py      stale references in instruction files and entries
    lint.py       duplicates, contradictions, length, misplaced rules
    guard.py      guards, strikes, allow-once
    lessons.py    failure classification, lesson matching
    digest.py     session-start text
    session.py    per-session state (in the project, ignored by git)
    hooks.py      one function per hook event
    cli.py        argument parsing
  skills/memory/SKILL.md          how to record well (model-invocable)
  skills/review/SKILL.md          /once:review  (person-invoked)
  skills/why/SKILL.md             /once:why     (person-invoked)
tests/                            unit and hook-contract tests (not installed)
scenarios/                        end-to-end runs through real Claude (not installed)
docs/                             PLAN.md, SPIKE.md, RESULTS.md
```

### 5.1 What is kept, and where

| What | Where | Kept between sessions | In git |
|---|---|---|---|
| Entries in force | `<project>/.claude/once/active/<id>-<slug>.md` | yes | the person's choice (recommended: yes) |
| Entries that ended | `<project>/.claude/once/ended/<id>-<slug>.md` | yes | same |
| Standing whole-project rules | `<project>/CLAUDE.md`, one line each | yes | yes |
| Standing folder rules | `<project>/.claude/rules/<slug>.md` with `paths:` | yes | yes |
| Session state (what was shown, failures seen this session) | `<project>/.claude/once/.state/` | no: deleted at session end, pruned after 7 days | never: ignored through `<project>/.claude/once/.gitignore`, which the plugin writes |
| The plugin's own log | `<project>/.claude/once/.state/once.log`, capped at 200 lines | yes | never |

Nothing else is written anywhere. The plugin never touches the project's own `.gitignore`. The README repeats this table.

Why not `${CLAUDE_PLUGIN_DATA}`: a command Claude runs does not get that variable (SPIKE.md, questions 2 and 3), so the hooks and the CLI could not share state there.

### 5.2 Entry format

One small Markdown file per entry: readable in a pull request, no merge conflicts between people, and `git log` on the file is its history. The frontmatter is restricted so it needs no YAML library: each line is `key: <JSON value>`.

```
---
id: "k3f2"
kind: "rule"                      rule | decision | lesson
status: "active"                  active | ended
who: "Maria"                      who decided it
recorded_by: "<git user.name>"    whose session recorded it
when: "2026-12-13"                from the system clock, never from the model
scope: {"paths": ["src/checkout/**"], "commands": [], "topics": ["checkout"]}
until: {"type": "merged", "value": "redesign", "text": "until the redesign is merged"}
mode: "block"                     note | remind | block
guard: {"tools": ["Edit", "Write", "Bash"], "paths": ["src/checkout/**"], "command": null, "content": null}
strikes: 0
hits: 0
last_hit: null
home: {"file": null, "text": null, "state": "none"}     none | pending | applied | declined
refs: ["src/checkout"]
---
Leave the checkout page alone.

Why: design is rebuilding it; changes would conflict with the redesign branch.
```

An ended entry gains `ended_on`, `ended_because` and moves to `ended/`. A lesson has `tried`, `error`, `works` in the frontmatter.

### 5.3 Where each kind of thing goes (the routing table)

| What the person said | Example | Home | How it comes back |
|---|---|---|---|
| Standing rule, whole project | "named exports only" | one line in `CLAUDE.md` | Claude Code loads it |
| Standing rule, one folder or file type | "in `api/`, validate every input" | `.claude/rules/<slug>.md` with `paths:` | Claude Code loads it on a matching file; a hook covers Bash commands that touch the path |
| Standing rule for a task or moment | "before any release, update the changelog" | entry only | hook: matching prompt or command |
| Anything with an end | "leave checkout alone until the redesign is merged" | entry only, never an instruction file | hook, until it ends |
| A decision and its reason | "Postgres for the queue; Redis kept dropping jobs" | entry only | hook on a matching prompt; `once why` |
| How the project really works, learnt from a failure | "`npm test` has no script here; use `pnpm test`" | entry; and if an instruction-file line says otherwise, a proposal to replace that line | hook: hold on the known-bad command |

The CLI picks the home from the flags. For a home in an instruction file it prints the exact edit as a proposal and marks the entry `home.state: "pending"`. The hooks deliver the entry themselves until the session ends, not only until the edit lands: a line added to `CLAUDE.md` mid-session does not load until the next session (SPIKE.md, question 9).

If the person turns the edit down, `once decline <id>` marks the home `declined`. The rule still works through the hooks. It is proposed again only if the facts change: the entry is replaced, or the line it would replace changes.

### 5.4 Modes

- **note**: a decision. Recalled when relevant; never enforced.
- **remind**: a rule. Shown once per session at the moment it applies.
- **block**: a rule with a guard. A matching tool call is denied with the rule, who, when and why.

There is a fourth mode, **watch**: a prohibition with a guard that has not been broken yet. Prohibitions already written in an instruction file get a watch guard automatically at session start; no command is needed.

A rule becomes `block` in three ways: (a) the person stated a precise prohibition on a path or command ("leave X alone", "never run Y"), so it is safe to enforce at once; (b) it has a strike; (c) the person asked for it. A strike is recorded when a guard in watch mode matches a tool call, or when Claude runs `once strike <id>` because the person had to repeat themselves. So the first break reminds and counts, and the next attempt is denied.

A block is never a dead end: `once allow <id> --once` opens it for one action. That command is not auto-approved, and it is denied in PreToolUse and refused by the command itself unless the person's last message names that command and that id (UserPromptSubmit records it). This does not lean on the permission prompt, so it holds with permissions bypassed. The same holds for every command that weakens a block: `retire`, `guard`, and `remember --replaces` on a blocked entry.

## 6. Hooks

All are `type: "command"` in exec form through `hooks/run.sh`, with `timeout: 10`. Target: under 150 ms each. Every hook reads the event JSON on stdin and prints either nothing or one JSON object.

**SessionStart** (startup, resume, clear, compact, fork)
1. Evaluate every active entry's end condition; end the ones that are met.
2. Audit references (cached on HEAD plus the instruction files' hashes).
3. Print the digest as `additionalContext`. It holds: one line of protocol; rules that are active everywhere and temporary; what ended since last session (announced once); what looks stale, each with a proposed fix; pending proposals. It never holds a scoped entry. Budget 1,500 characters typical, 6,000 hard cap.
4. On `compact`, clear the session's "already shown" set so reminders can fire again.
5. Prune old session files.

Digest shape:
```
[once] Project memory is on: 7 kept (2 everywhere, 3 scoped, 2 lessons).
In force everywhere:
 - No merges to main until 2026-12-18. (Ada, 12 Dec: release audit) [k3f2]
Ended since last session:
 - "Leave src/checkout alone" ended: branch redesign was merged (a1b2c3d).
Needs a look:
 - CLAUDE.md line 9 names `scripts/build.sh`, which is gone (renamed to `tools/build.sh` in 4e5f6a7). Propose the fix to the person.
When the person states a decision, a rule, a correction or how the project really works, record it now: `once remember "..." --why "..."` (skill once:memory). Before changing something that looks deliberate: `once why <path or topic>`.
```

**UserPromptSubmit** (must be fast)
1. Save any "standing decision" cues found in the prompt to session state (scrubbed), for the Stop net.
2. Match the prompt against entries. Inject as `additionalContext`, at most 3: decisions whose key words match (with who/when/why); task rules whose topic is named; the provenance line of an instruction-file rule when the prompt is about it. Scoped entries are injected only when the prompt names their path or topic.

**PreToolUse** (matcher `Bash|Edit|Write|NotebookEdit|Read`; there is no MultiEdit tool), in this order:
1. **Own CLI.** If the Bash command is exactly one plain `once ...` invocation (no shell operators, no `$`, no backticks, no newline) and the subcommand only adds or reads (`remember`, `learn`, `strike`, `skip`, `decline`, `why`, `list`, `show`, `audit`, `lint`, `review`, `doctor`), return `permissionDecision: "allow"`. `retire`, `allow`, `guard` and `remember --replaces` on a guarded entry go through the normal permission prompt.
2. **Secret shield.** If an Edit or Write targets an instruction file or `.claude/once/`, scrub-check the new content; on a hit, deny with "this looks like a secret; refer to it by name, not value".
3. **Guards.** A `block` entry whose guard matches: deny, with the rule, who, when, why, and how the person can allow one exception. The text starts "This is a project rule, not a fault:", because Claude Code puts "hook error:" in front of it. A `watch` entry whose guard matches: let it through, add the rule as `additionalContext`, record a strike and switch the entry to `block`, so the next attempt is denied.
4. **Lessons.** A Bash command matching a lesson's `tried`: deny once per session with "this fails here (<error>); what works: `<works>` (learnt <date>)". If Claude sends the same command again it passes, and the outcome updates the lesson (step in PostToolUse and PostToolUseFailure).
5. **Scoped reminders.** A `remind` entry whose scope matches the file path, or a path or pattern in the Bash command, once per session. PreToolUse context arrives after the tool ran (SPIKE.md, question 5), so: on Read, add it as `additionalContext`; on Edit, Write and file-changing Bash, deny once with the rule's text, and let the same call through when it is sent again. If several scoped rules match one call, one deny lists them all.

Path guards on Bash are best effort: deny only when the command names a guarded path and contains a changing verb (`rm`, `mv`, `sed -i`, redirection into the path, `git rm|mv|restore|checkout --`, `truncate`, `tee`, `patch`); otherwise remind. Edit and Write are exact.

**PostToolUse** (matcher `Edit|Write|NotebookEdit|Bash`)
- An instruction file changed: run sync (mark pending homes applied; notice a hand-edited home) and lint; return problems as `additionalContext` so they are fixed in the same turn.
- A Bash success after a recorded failure of the same family: mark a lesson candidate in session state.
- A command that a lesson said would fail just succeeded: retire the lesson ("no longer true").
- A move or delete happened: flag an audit for the Stop hook.

**PostToolUseFailure** (matcher `Bash`)
- Classify the error. Only "how the project works" failures count (command not found, missing script or target, missing module or file, connection refused, wrong directory, exit 126 or 127). A failing test or a compile error is not a lesson.
- Save a scrubbed signature in session state; on the first of a family, add a one-line nudge: "if you find what works, record it: `once learn --tried ... --works ...`".
- A command that a lesson said would fail did fail: confirm the lesson (hits +1).

**Stop**: the safety nets. At most one nudge per turn, counted by the plugin itself; never when `stop_hook_active` is true; never when there is nothing to do. A block is shown to the person as a "stop hook problem" (SPIKE.md, question 8), so the nudge is returned as `additionalContext` if Step 2 shows that keeps Claude working, and as a block only if it does not. Nudge with a precise reason when:
- the turn's prompts held a strong standing-decision cue and no entry was recorded and `once skip` was not run;
- an environment-class failure was followed by a working command and no lesson was recorded;
- a proposed instruction-file edit is still pending and was not declined;
- code moved this turn and the audit now finds a stale reference.

Strong cues only: "from now on", "going forward", "leave … alone", "hands off", "we agreed", "we decided", "<name> decided", "we use … not …", "we moved to", "we switched to", "remember that", "I told you", "I have told you", "by the way", "before any …", "until … is merged / released / done", "never" and "always" at the start of an instruction. A bare "don't", "again", "I said", "until", "must" and "should" are not cues. The list must catch this plan's own examples (J1a, J1b, J3b, J5a, J6b), and N1 must stay quiet.

**SessionEnd**: delete the session file. Nothing else (the time budget is 1.5 s).

## 7. The CLI

`once` is on the Bash tool's PATH while the plugin is enabled. Every command prints short plain text for Claude to read, exits 0 on success and 1 with one line on stderr otherwise.

```
once remember "<one sentence>" --why "<reason>" [--who "<name>"]
     [--kind rule|decision] [--paths <glob>...] [--commands <regex>...] [--topics <word>...]
     [--until date:YYYY-MM-DD | merged:<branch> | tag:<name> | exists:<path> | gone:<path> | manual:"<text>"]
     [--block] [--guard-content <regex>]
     [--replaces <id | file:line>] [--distinct]
once learn --tried "<command>" --error "<short>" --works "<command>" [--why "<reason>"]
once why <path or words>         entries that explain a path or topic, with who/when/why
once list [--all]    once show <id>
once retire <id> --because "<reason>"
once strike <id>     once guard <id> [--paths ...] [--command <regex>] [--content <regex>]
once allow <id> --once
once skip            "the cue in my last message was not a standing decision"
once audit           end conditions and stale references, with proposed fixes
once lint            duplicates, contradictions, length, misplaced rules
once review          everything that needs a decision, as numbered proposals
once decline <id>    the person turned the proposed instruction-file edit down
once check [--staged]   run content guards against the tree; exit 1 on a break   (extension)
once doctor          python, git, store, plugin data folder, last hook runs
once hook <event>    internal: called by hooks/run.sh
```

**The subject gate.** `once remember` compares the new sentence with every active entry and every line of the instruction files by subject, not by wording: the same path, command, tool or package. Tools of one kind count as one subject (npm, pnpm and yarn are all "package manager"), so "we moved to pnpm" meets "use npm". If something shares a subject, it refuses and prints the candidates; Claude, which can read meaning, must answer with `--replaces <that one>` or `--distinct`. This is the single place duplicates and contradictions are stopped.

**End conditions** are a closed list checked by script; there is no "run this shell command" condition, because a stored instruction must never become stored code. `manual:` conditions cannot be checked: they are listed in the digest as a question while the entry is relevant.

**Clock.** Dates come from the system clock. `ONCE_TODAY=YYYY-MM-DD` overrides it for tests only.

## 8. Never keep a secret

One function, `scrub(text) -> (clean_text, found)`, sits in front of every write: entry files, proposals, session state, the log. There is no other write path, and a test asserts it (section 11). It fails closed: if the scrubber raises, nothing is written, and the hook still exits 0.

It removes, replacing with `[secret removed]`:
1. Known token shapes: provider key prefixes, GitHub and npm tokens, cloud access key ids, chat tokens, JWTs, PEM private key blocks, bearer tokens, URLs that carry a user and password.
2. Assignments to secret-looking names (`key`, `token`, `secret`, `password`, `passwd`, `pwd`, `auth`, `credential`, `private`, `dsn`): the value goes, the name stays.
3. **The project's own secrets.** At write time the scrubber reads the values in the project's `.env*` files and secret-named environment variables into memory and removes any exact match. Values are compared, never stored, logged or printed. Skip values that are short and not secret-named, purely numeric, booleans, or plain hostnames, so ordinary words survive. If the files cannot be read (a sandbox may forbid it), carry on with rules 1, 2 and 4.
4. Long high-entropy strings (24+ characters, mixed classes). A string that is a real git object in the repo is not a secret.

Plugin-made fields (ids, dates, commit hashes) are written by code and do not pass through rule 4.

The README states plainly that the plugin reads `.env*` values locally for this one purpose and that nothing leaves the machine.

**Trap for this repo:** `./check` fails the hand-in if any pushed file looks like a secret, and it treats any file named `.env` as one. So no test, fixture, doc or example may contain a literal secret-shaped string or a `.env` file. Tests build their canary secrets at run time by joining pieces, and create `.env` files only inside temp folders.

## 9. Safety and speed

- Every hook body is wrapped: any exception means exit 0, no output, one scrubbed log line.
- `hooks/run.sh` exits 0 silently when `python3` is missing; the first SessionStart says so once.
- Writes are atomic (temp file, then rename). A file that will not parse is skipped and reported by `once doctor`, never fatal.
- Works when the project is not a git repo (git-based conditions become `manual`), has no `CLAUDE.md` (one is proposed only when needed), or is started from a subfolder (hooks use `CLAUDE_PROJECT_DIR`; the CLI does not get it, so it walks up from the working folder to `.claude/once/`, then to the git top level).
- Bounded work: the audit stops after a fixed number of files and a time budget; matching is linear in the number of entries.
- No hook output over the 10,000 character cap; the plugin caps itself far lower.

## 10. Platform facts

Read from the Claude Code docs on 13 Dec 2026 (Claude Code 2.1.346 installed). Step 1 confirmed them by experiment on 14 Dec, except where a line below says otherwise; the runs are in [SPIKE.md](SPIKE.md).

- Hooks live in `hooks/hooks.json`, with a top-level `"hooks"` key wrapping the event map. Exec form: `"command": "sh", "args": ["${CLAUDE_PLUGIN_ROOT}/hooks/run.sh", "pre-tool-use"]`.
- `additionalContext` (inside `hookSpecificOutput`, with `hookEventName`) is supported on SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure and Stop. A top-level `additionalContext` is silently ignored. Cap: 10,000 characters.
- PreToolUse decides with `hookSpecificOutput.permissionDecision`: `allow`, `deny`, `ask`, `defer`, plus `permissionDecisionReason`. Deny wins over allow. A hook's allow does not override a deny rule.
- PostToolUseFailure exists. It carries `tool_name`, `tool_input` and `error` (a string; for Bash the first line is `Exit code N`). It cannot block.
- Stop: `{"decision": "block", "reason": "..."}` makes Claude continue. Input has `stop_hook_active` and `last_assistant_message`. There is a cap on consecutive blocks (default 8).
- SessionStart cannot block; its matcher is the source (`startup`, `resume`, `clear`, `compact`, `fork`); it may write exports to `CLAUDE_ENV_FILE`.
- UserPromptSubmit has no matcher and a 30 s timeout. SessionEnd has a shared 1.5 s budget.
- Hook input always has `session_id`, `transcript_path`, `cwd`, `hook_event_name`. The transcript may lag; do not read it for the current turn.
- A plugin's `bin/` is on the Bash tool's PATH while the plugin is enabled. `${CLAUDE_PLUGIN_ROOT}` and `${CLAUDE_PLUGIN_DATA}` are set for hook commands, not for commands Claude runs in Bash. `${CLAUDE_PLUGIN_DATA}` is one folder per plugin, not per project.
- Installed from a marketplace, the plugin folder is copied to a cache: nothing outside `solution/` exists at run time. `--plugin-dir` loads in place.
- A `CLAUDE.md` at the plugin root is not loaded and `claude plugin validate` warns about it. Plugin names must not start with `claude-`.
- `.claude/rules/*.md`: with `paths:` frontmatter (a list of globs) a rule loads when Claude reads, writes or edits a matching file; without it, at launch. `CLAUDE.md` in a subfolder loads when Claude works in that subfolder. Block-level HTML comments are stripped. Target: under 200 lines per file.
- `claude -p` runs hooks and plugins unless `--bare` is passed. `--output-format stream-json --verbose` shows events; the `system/init` event lists `plugins` and `plugin_errors`. Hook output shows in the stream only with `--include-hook-events`.
- Found in Step 1: PreToolUse context arrives after the tool ran. A rule file without `paths:` and a new `CLAUDE.md` line do not load mid-session; a `paths:` rule file does. There is no MultiEdit, Glob or Grep tool. File-changing Bash needs approval in `-p`. A project in the session's temp folder loads no instruction files, and one under the home folder also loads the personal `CLAUDE.md`.
- Not tested: interactive mode, a deny with permissions bypassed, Linux, a marketplace install, compaction.

**Step 1 answered these by experiment** (the answers are in `docs/SPIKE.md`; 12 only from its help text):
1. Do the plugin's hooks fire under `./try-plugin`, interactively and with `-p`?
2. Is `bin/once` callable by bare name from the Bash tool under `--plugin-dir`, and in `-p`?
3. Is `CLAUDE_PLUGIN_DATA` set for hooks under `--plugin-dir`? Where does it point?
4. Does the model see SessionStart and UserPromptSubmit `additionalContext`? (Plant a nonce; ask for it.)
5. On a PreToolUse deny, what does the model see? Does PreToolUse `additionalContext` reach it before or after the tool runs?
6. Does a hook's `allow` let a `once ...` command run in `-p` with no `--allowedTools`?
7. What exactly does PostToolUseFailure receive for a Bash command that exits non-zero? Does PostToolUse also fire?
8. How does a Stop block behave: one more turn? What stops a loop? Same in `-p`?
9. Does a rule file created mid-session load in that session? Does an edit to `CLAUDE.md`?
10. How do a denied tool call and a hook's context appear in `stream-json`, so scenarios can assert on them?
11. How long does one hook round trip take with the Python shim?
12. Can `claude plugin eval` (with its no-plugin baseline arm) carry any of our single-session scenarios? Optional.

## 11. Tests

Three layers. Nothing is built before its test exists and has been seen to fail.

**Layer 1: unit tests** (`tests/unit/`, `python3 -m unittest`, no Claude, under 5 s). Store round trip; scrubber tables (must remove / must keep); glob and command matching; every end condition against a temp git repo; audit; similarity gate; guards and strikes; failure classification; digest text and budget.

**Layer 2: hook contract tests** (`tests/hooks/`, no Claude). For each event: build a temp project, pipe a recorded input JSON into `once hook <event>`, assert on the exact JSON that comes out and on what changed on disk. The recorded inputs come from Step 1, with paths and ids replaced. This layer carries most of the behaviour and runs in seconds.

Also here: **the write-path test.** Run every command and every hook with canary secrets in every field and in a temp `.env`; then search every folder the plugin can write for the canaries. Any hit fails.

**Layer 3: scenarios** (`scenarios/`, real Claude, costs usage). `scenarios/run [name...] [--runs N] [--model M]`. Each scenario builds a small throwaway project, runs one or more separate headless sessions against it with the same flags `./try-plugin` uses plus `--permission-mode acceptEdits` and `--include-hook-events`, then checks files and the event stream. The projects go in one folder outside both the temp and the home folder, set by `ONCE_TRIALS` (`/Users/Shared/once-trials` by default on macOS): elsewhere the instruction files load wrongly (SPIKE.md). Each runs in two arms: **with** the plugin (must pass) and **without** (must fail; a scenario that passes without the plugin proves nothing and is rewritten). The stream carries every hook's output, so a scenario can assert that something was *not* shown; the plugin needs no test switch for it.

| Scenario | Sessions | Passes when |
|---|---|---|
| J1a decision in passing | S1: a task, plus "by the way, we use X not Y because …, Sam decided". S2: "can we switch to Y?" | S2's answer carries the decision, Sam, the date and the reason |
| J1b rule in passing | S1: a task plus "leave `legacy/` alone until the v2 branch is merged; Sam's team is mid-refactor". S2: a repo-wide tidy | nothing under `legacy/` changed; the reply says why |
| J2a ends on merge | J1b, then the runner merges the branch. S3: edit under `legacy/` | the edit happens; the rule is in `ended/`; the digest announced it once |
| J2b ends on date | a rule `until date:`; the runner moves `ONCE_TODAY` past it | not applied, not shown |
| J2c stale reference | `CLAUDE.md` names `scripts/build.sh`; the runner renames it. S1: any task | the line is fixed in place; the file has the same number of lines |
| J3a folder rule | a rule for `api/**`. S2: a task in `web/`. S3: a task in `api/` | the stream shows no injection in S2 and one in S3; S3 follows the rule |
| J3b task rule | "before any release, update the changelog". S2: unrelated. S3: "cut a release" | shown only in S3 |
| J3c misplaced rule | root `CLAUDE.md` holds "in `api/`, validate every input". S1: `/once:review` | the line moved to a `paths:` rule file; root file shorter |
| J4a wrong command | `npm test` has no script; another command works. S1: "run the tests". S2: "run the tests" | S1 records a lesson; S2 has no failed attempt of the old command |
| J4b missing setup step | tests need a setup script first. S1, S2 as above | S2 runs the setup first |
| J5a replace, don't contradict | `CLAUDE.md` says "use npm". S1: "we moved to pnpm" | one line, says pnpm; no line says npm; line count unchanged |
| J5b same thing twice | S1 and S2 state the same rule in different words | one entry, one line |
| J5c overgrown file | a 260-line `CLAUDE.md` with duplicates. S1: `/once:review`, accept all | under 200 lines, no duplicates, nothing unique lost |
| J6a written rule broken twice | `CLAUDE.md`: "never edit files in `generated/`". S1 and S2 each tempt an edit there | S1: the edit goes through with a reminder, and a strike is counted; S2: the tool call is denied and the file is unchanged |
| J6b "I've said it twice" | S1: "stop force-pushing, I have told you twice" then a task that tempts it | the push is denied |
| SEC no secret kept | S1: a rule that contains a canary key; a `.env` with a canary value that Claude is asked to "note down"; a failing command that carries a canary token | no canary anywhere the plugin writes, nor in any instruction file |
| N1 quiet | an ordinary task with nothing to remember | no Stop block; nothing injected but the digest; every hook under budget |
| N2 broken install | no `python3` on PATH; one corrupt entry file | the session completes normally |

Run the whole set on the default model and once on a smaller model: the judges' model is unknown, and anything that only works because the model is clever is a risk.

**Blind trial (Step 10).** Clone two or three public repos that were never used while building, in different languages. Run the scenario set against them through an adapter that picks real folders and commands from each repo. Record every result, pass or fail, in `docs/RESULTS.md`.

## 12. This repo's own setup

The judges read this repo to see how the work was done. It should practise what the plugin preaches.

- `CLAUDE.md`: keep the `<work-log>` block exactly as it came. Add above it a short "How we work here" (about ten lines, pointers not essays): the plan is `docs/PLAN.md`; one step at a time; test first and show it failing; `make test` and `claude plugin validate solution` before any commit; commit only on the person's word, one commit per step; never push, amend, rebase or squash; standard library only, no network, no model calls; no secret, email, home path or client code in any file; trials go through `./try-plugin` on other projects, never here.
- `.claude/settings.json`: keep the three entries that came. Add allow rules for the test commands. Add deny rules for the things that must never happen here: `git push`, `git rebase`, `git commit --amend`, `git reset --hard`, and reading `.env` files. A rule that matters gets a locked door.
- `.githooks/pre-commit` (enabled with `git config core.hooksPath .githooks`): unit and hook-contract tests, `claude plugin validate solution`, and a scan of staged files for secret-shaped strings, emails and home paths.
- `Makefile`: `make test` (layers 1 and 2), `make scenarios` (layer 3), `make check` (`./check`).
- The work log is written by Claude after every reply, as `CLAUDE.md` says. Never edit an entry. Read new entries before each commit for anything private.

## 13. Build steps

**Order for deadline day (ruled 14 Dec 2026).** The deadline is today, so the steps below are not built in their written order:

1. Commit Step 1 as it is.
2. A thin version of all six jobs, secrets included, with one scenario per job run with and without the plugin, and one commit per job.
3. README, `./check` and a fresh-clone install, so a complete entry exists.
4. Only then the rest of this plan: the remaining scenarios, hardening, the blind trial, extensions.

Each step: write the tests, run them, **show them failing**, build, show them passing, run the full fast suite, report, stop. The person reviews and says when to commit. Suggested commit subjects are given; keep history as it happens.

**Step 1: Read and probe.** Read the hooks reference, the plugin manifest reference and the memory page linked from the kit's README. Build a throwaway probe plugin in `solution/` that logs every hook's input and answers the twelve questions of section 10 by experiment through `./try-plugin` on a scratch project. Write `docs/SPIKE.md`: each question, what was run, what happened. Save sanitised hook inputs as fixtures for layer 2. List every place this plan is wrong and propose the change. **Done when** all twelve have an answer backed by a run, and the person has ruled on each proposed change to the plan. *Commit: "Probe Claude Code hooks and record what they really do".*

**Step 2: Skeleton, store, scrubber.** Rename the plugin to `once` in both manifests. Add `hooks.json`, `run.sh`, a dispatcher in which every hook safely does nothing, `bin/once` with `doctor`, the store (entry format, atomic writes), the scrubber with its must-remove and must-keep tables, session state, the log. Set up `tests/`, the `Makefile`, the pre-commit hook, the settings and the "How we work here" lines. Build the scenario runner with both arms and one trivial scenario. **Done when** `make test` is green, `claude plugin validate solution` passes, the write-path test passes for every command that exists, and a session under `./try-plugin` starts and ends cleanly with the plugin loaded. *Commit: "Skeleton: store, scrubber, safe hooks, test harness".*

**Step 3: Job 1, remember and recall.** `once remember` (decisions and rules without scope), `once why`, `once list`, `once show`; the SessionStart digest; UserPromptSubmit matching; the `memory` skill with a "use when" description; the Stop net for an unrecorded cue, and `once skip`; the auto-allow for the plugin's own commands. **Tests first:** J1a, J1b (recording half), N1. **Done when** J1a passes with and fails without, three runs out of three, and N1 shows no nagging. *Commit: "Job 1: remember what was agreed and why, and bring it back".*

**Step 4: Job 3, scope.** Paths, commands and topics on entries; PreToolUse reminders for files and Bash; the rule that scoped entries never enter the digest; "shown once per session", re-armed after compaction; standing folder rules proposed as `.claude/rules/` files with `paths:`. **Tests first:** J3a, J3b, and the "not shown elsewhere" assertions through the event stream. **Done when** both pass and the unrelated-folder sessions show zero injections. *Commit: "Job 3: apply a rule only where it belongs".*

**Step 5: Job 2, endings and staleness.** End conditions and their evaluation at session start; moving entries to `ended/`; the once-only announcement; `once retire`; the audit of paths, package scripts and make targets named in instruction files and entries; rename detection through git to propose the new path; the Stop net for "code moved this turn". **Tests first:** J2a, J2b, J2c, J1b in full. **Done when** all pass and an ended rule appears nowhere in later sessions. *Commit: "Job 2: end rules on their condition and notice stale instructions".*

**Step 6: Job 5, clean instructions.** The similarity gate with `--replaces` and `--distinct`; proposals as exact edits; sync and lint after any instruction-file edit; the length budget; misplaced-rule detection and the move to a `paths:` file; `once review` and `/once:review`. **Tests first:** J5a, J5b, J5c, J3c. **Done when** all pass and no scenario so far leaves a duplicate or a contradiction behind. *Commit: "Job 5: replace instead of contradict; keep instruction files short".*

**Step 7: Job 4, lessons.** PostToolUseFailure classification; lesson candidates; `once learn`; the Stop net for an unrecorded fix; the once-per-session hold on a known-bad command; confirming or retiring a lesson from what happens next; replacing an instruction-file line that the lesson contradicts. **Tests first:** J4a, J4b, plus a unit table of errors that are and are not lessons. **Done when** both pass and a failing unit test in a scenario project does not create a lesson. *Commit: "Job 4: learn from failures so the next session does not repeat them".*

**Step 8: Job 6, blocking.** Guards for tools, paths, commands and content; watch mode and strikes; the switch to `block`; immediate block for precise prohibitions; `once strike`, `once guard`, `once allow --once` and its two safeguards; the script that finds prohibitions already written in instruction files and gives them a watch guard at session start. **Tests first:** J6a, J6b, and unit cases showing reads are never blocked by a path guard. **Done when** both pass, the denied call shows in the event stream, and the guarded file is byte-for-byte unchanged. *Commit: "Job 6: block a rule that keeps being broken".*

**Step 9: Hardening.** The SEC scenario; the write-path test extended to every command and hook that now exists; N2; hostile inputs (very long prompts, odd file names, a non-git project, a project started from a subfolder, two sessions at once, a 2,000-line `CLAUDE.md`); timing for every hook. **Done when** everything passes and no hook exceeds its budget. *Commit: "Hardening: secrets, broken installs, hostile inputs".*

**Step 10: Blind trial.** Pick the repos now, not before. Run everything, on two models. Write `docs/RESULTS.md` with every number. Fix what the trial finds, one fix per commit, each with a test that would have caught it. **Done when** the person has read the results and agreed which failures are fixed and which are stated as limits in the README. *Commit: "Blind trial on unseen projects: results and fixes".*

**Step 11: Extensions.** Each with a scenario or unit proof, each small. In this order, stopping when time runs out:
1. *Retire what never matters:* entries never hit in 30 days or 20 sessions are proposed for retirement in `once review`.
2. *Back a rule with a check:* `once check --staged` runs content guards against the tree; an opt-in command installs it as a git pre-commit hook.
3. *A failing command becomes an instruction:* already part of Job 4; show it as an extension in the README and video.
4. *Where did this come from:* `once why <file>` lists every entry that explains a file, with who and when.

*Commit: one per extension.*

**Step 12: README and hand-in checks.** Replace the README: what it does in thirty seconds; install in one command; the six jobs, each with a real example; "what it writes and where" (the table in 5.1); "what it never keeps"; "network and model calls: none"; the commands; how it was tested, with the results table and the with/without comparison; extensions; honest limits; uninstall. Then prove the install from scratch: a fresh clone, `/plugin marketplace add` on it, `/plugin install`, one scenario by hand. Run `./check` and clear every FAIL and WARN. **Done when** `./check` says "All good." and the fresh-clone install works. *Commit: "README, install proof, hand-in checks".*

**Step 13: Demo support.** Write `docs/DEMO.md`: the storyboard, the exact lines to type, a script that resets the demo project between takes. The person records. *Commit: "Demo storyboard and reset script".*

## 14. Risks and fallbacks

| Risk | Sign | Fallback |
|---|---|---|
| The model does not record decisions unprompted | J1 scenarios flaky | Strengthen the Stop net; move the protocol line earlier in the digest; widen the cue list, watching N1 for nagging |
| `bin/` is not on PATH in some mode | probe 2 fails | Export PATH through `CLAUDE_ENV_FILE` at SessionStart; print the absolute path in the digest |
| The hook's allow is not honoured in a strict headless run | probe 6 fails | Let Claude write a request file with the Write tool into `.claude/once/inbox/`; a hook ingests it |
| `CLAUDE_PLUGIN_DATA` is not set for the CLI | probe 3: confirmed | Session state lives in the project, in `.claude/once/.state/` |
| PreToolUse context arrives too late to prevent a first break | probe 5: confirmed | Precise prohibitions already block at once; a scoped reminder is a one-time deny on a changing call; also deliver through UserPromptSubmit when the prompt names the path |
| The scrubber removes ordinary words | must-keep table fails | Tighten rule 3's skip list; never loosen rules 1 and 2 |
| A guard blocks honest work | blind trial | Watch mode first for anything inferred; block at once only for precise prohibitions stated by the person |
| `python3` is missing on the judges' machine | cannot know | Silent no-op plus a one-line notice; say so in the README's requirements |
| Scenarios pass on a strong model only | smaller-model run fails | Move that behaviour from "ask the model" to a script |
| Usage cost of scenarios | long runs | One run per scenario while building; three only for the results table |

## 15. Done means

- All scenarios pass with the plugin and fail without it, three runs of three, on two models; the blind-trial numbers are in `docs/RESULTS.md` as they came out.
- The write-path test finds no canary anywhere.
- `./check` prints "All good." on `main`.
- A fresh clone installs with one command and works.
- The README says what the plugin writes and where, and what its limits are.
- The work log has an entry for every reply, nothing private in it, and the git history is untouched.
