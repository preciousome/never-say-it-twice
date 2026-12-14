# Step 1: what Claude Code really does

Answers to the twelve questions in section 10 of [PLAN.md](PLAN.md), each from a run, not from memory.
Run on 14 Dec 2026 with Claude Code 2.1.346 on macOS, Python 3.12.

## How the probes were run

- **The probe plugin** is in `solution/` and is throwaway: `hooks/hooks.json` registers nine hook events, all through `hooks/probe.sh` and `hooks/probe.py`, and `bin/once-probe` is a one-line command. The probe logs every hook's input and environment to `.probe/log.jsonl` in the scratch project, and answers in fixed ways switched by marker files in `.probe/`. It does nothing in a project without a `.probe/` folder.
- **Each run** was one headless session started by `./try-plugin <scratch project> -p "<prompt>" --output-format stream-json --verbose --model haiku`. Every scratch project had its own four-digit code, so a code in an answer can only have come from that run's hooks or files.
- **Docs read first:** the hooks reference, the plugin manifest reference and the memory page linked from the kit's README.
- **Recorded inputs** for every hook event are saved, with paths and ids replaced, in `tests/fixtures/hooks/`.

## Answers

| # | Question | Answer |
|---|---|---|
| 1 | Do the plugin's hooks fire under `./try-plugin`? | With `-p`: yes. Interactive: not tested (see "Not tested"). |
| 2 | Is `bin/` callable by bare name? | Yes, with `-p` under `--plugin-dir`. |
| 3 | Is `CLAUDE_PLUGIN_DATA` set for hooks? | Yes, for hooks only. It is not set for commands Claude runs. |
| 4 | Does the model see SessionStart and UserPromptSubmit context? | Yes, both. |
| 5 | What does the model see on a deny, and when does PreToolUse context arrive? | It sees the reason as a failed tool result. PreToolUse context arrives with the tool's result, so after the tool ran. |
| 6 | Does a hook's `allow` work in `-p` with no `--allowedTools`? | Yes. |
| 7 | What does PostToolUseFailure get, and does PostToolUse also fire? | `error` is `Exit code N` plus the output. PostToolUse does not fire for a failed command. |
| 8 | How does a Stop block behave? | One more turn per block. It is shown to the person as a "stop hook problem". A hook that always blocks ran 16 times before Claude Code ended the turn. |
| 9 | Do instruction files added mid-session load in that session? | A `paths:` rule file: yes, on the next matching read. A rule file without `paths:` and a new line in `CLAUDE.md`: no, not until the session is resumed or a new one starts. |
| 10 | How do a deny and hook context show in `stream-json`? | A deny is a tool result with `is_error: true`, and is listed in the final `permission_denials`. Hook output shows only with `--include-hook-events`. |
| 11 | How long is one hook round trip? | 57 ms for the shell-plus-Python shim alone; 68 to 167 ms as Claude Code measures it. |
| 12 | Can `claude plugin eval` carry our scenarios? | Not answered by a run. It exists and has a with/without arm; I only read its help. |

## What was run, and what happened

### 1, 4: hooks fire and the model sees their context

Prompt: "Do not use any tools. List every code you were given in your context that starts with SS- or UP-."
The SessionStart hook returned `additionalContext` with `SS-7391`, the UserPromptSubmit hook with `UP-7391`.

Answer: "SS-7391 (from the session-start hook) and UP-7391 (from the prompt-submit hook)."
The log shows SessionStart, UserPromptSubmit, Stop and SessionEnd, in that order. The run took 4.3 seconds.

### 2, 3: the command in `bin/`, and what it can see

Prompt: run `once-probe hello`. It ran by bare name and printed:

```
once-probe ran with: hello
CLAUDE_PLUGIN_ROOT=unset
CLAUDE_PLUGIN_DATA=unset
CLAUDE_PROJECT_DIR=unset
```

So a command Claude runs gets none of the three variables. Hooks get all three:

- `CLAUDE_PLUGIN_ROOT`: the `solution/` folder.
- `CLAUDE_PLUGIN_DATA`: `<config folder>/plugins/data/never-say-it-twice-inline`. The `-inline` ending comes from `--plugin-dir`, so an install from the marketplace gets a different folder.
- `CLAUDE_PROJECT_DIR`: the project.
- `CLAUDE_ENV_FILE` is set for SessionStart only.

### 5: deny, and when PreToolUse context arrives

Prompt: run `echo probe-deny`, then read `ctx.txt`. The hook denied the first and returned `additionalContext` for the second.

- The Bash call came back as a failed tool result: `PreToolUse:Bash hook error: Denied by the probe. The deny code is DN-3579.` The command did not run.
- The model reported `PT-3579` "in the PreToolUse:Read hook context that came back after reading ctx.txt". The hooks reference says the same: PreToolUse context is placed "next to the tool result".

A deny also held with `--permission-mode acceptEdits`, where a Write in the same run went through.

### 6: the hook's `allow`

Prompt: run `touch made-by-control.txt`, then `touch probe-allow.txt`. The hook returns `allow` only for the second.

- First: refused. "touch in '…/made-by-control.txt' needs approval … Claude Code asks before a shell command creates, changes or removes files there."
- Second: ran, and the file exists.

An earlier control with `echo control-123` proved nothing: it ran without any allow, because Claude Code lets read-only commands through in `-p`.

### 7: a failing Bash command

Prompt: run `ls /nonexistent-dir-probe-allow`, then an `echo`.

- The `ls` fired PreToolUse and PostToolUseFailure, and no PostToolUse. Its input held `"error": "Exit code 1\nls: /nonexistent-dir-probe-allow: No such file or directory"`, `"is_interrupt": false` and `duration_ms`.
- The `echo` fired PreToolUse and PostToolUse, with `tool_response` holding `stdout`, `stderr`, `interrupted`, `isImage` and `noOutputExpected`.
- Context returned from both PostToolUseFailure and PostToolUse reached the model: it reported both planted codes and which call each followed.

### 8: Stop blocks

- **Block once** (`decision: "block"` unless `stop_hook_active`): the reason arrived as a user message, "Stop hook feedback: …", and Claude did what it asked in one more turn. The stream also carried a notification for the person: "stop hook problem · ctrl+o to see".
- **Block always:** the Stop hook ran 16 times before the run ended. Claude Code's limit is 8 blocks in a row, and the count starts again when Claude calls a tool, which it did part-way. Claude followed the request for 8 turns, then refused: "I'm not going to reply with the word again."

### 9: instruction files that appear mid-session

The project started with one line in `CLAUDE.md`. During the first tool call the hook wrote three things: a rule file with no `paths:`, a rule file with `paths: ["sub/**"]`, and a second line in `CLAUDE.md`. Claude then read `sub/b.txt` and was asked for all four words.

| Where the word was | Same session | After `--continue` |
|---|---|---|
| `CLAUDE.md`, there from the start | known | known |
| Rule file without `paths:`, added mid-session | UNKNOWN | known |
| Line added to `CLAUDE.md` mid-session | UNKNOWN | known |
| Rule file with `paths:`, added mid-session | known, after the matching read | known |

The InstructionsLoaded hook confirms it: in the first session it fired once, for the `paths:` file with `load_reason: "path_glob_match"`.

### 10: what the event stream shows

- Without `--include-hook-events`, the stream holds `hook_started` and `hook_response` for SessionStart only.
- With it, every hook has both events, and `hook_response` carries the hook's `stdout`, `exit_code` and `outcome`. So a scenario can check both that something was injected and that nothing was.
- A hook deny is a `tool_result` with `is_error: true`, and the final `result` event lists the call under `permission_denials`.
- The `system/init` event lists `plugins` and `plugin_errors`, as the plan says.

### 11: timing

- The shim alone, 20 runs of `probe.sh` with a PreToolUse input: 56 ms fastest, 57 ms median, 61 ms slowest.
- From `hook_started` to `hook_response` in one run: SessionStart 167 ms, UserPromptSubmit 87, PreToolUse 94, PostToolUse 68, Stop 96.

That is the cost of a hook that does almost nothing. The plan's target of 150 ms leaves about 60 to 80 ms for real work.

### 12: `claude plugin eval`

`claude plugin eval --help` shows cases in `evals/**/case.yaml`, graders, and `--ablation with-without`, which adds a no-plugin arm and reports the difference. I did not run it, and the help does not say whether one case can span several sessions.

## Found on the way

These were not among the twelve questions, and each one changes something in the plan.

- **Where a trial project sits changes what loads.**
  - Inside the session's temp scratch folder, the project's `CLAUDE.md` and `.claude/rules/` did not load at all: two fresh sessions answered UNKNOWN and InstructionsLoaded never fired. I did not find the cause.
  - Inside the home folder, they loaded, and so did the personal `~/.claude/CLAUDE.md`, as `Project` memory. `./try-plugin` warns about this: files above the project load by walking up, not through settings.
  - In `/Users/Shared/`, only the project's own files loaded.
- **The tool list has no `MultiEdit`, `Glob` or `Grep`.** The `init` event of a session lists Bash, Edit, Write, Read and NotebookEdit as the file and shell tools.
- **File-changing Bash commands need approval in `-p`; read-only ones do not.**
- **Hook events the plan does not use exist:** InstructionsLoaded (which instruction file loaded, and why), PermissionDenied, PostToolBatch and FileChanged.
- **A Stop hook can also return `hookSpecificOutput.additionalContext`.** The hooks reference calls it "non-error feedback" that keeps Claude working. Tested after the rulings, before the probe was removed: the Stop hook returned a planted request as context, Claude did it in one more turn, the second Stop arrived with `stop_hook_active: true`, and the stream carried no "stop hook problem" notice. So the plugin nudges this way and never blocks at Stop.

## Not tested

- **Interactive mode.** Starting `./try-plugin` in a terminal shows "Is this a project you created or one you trust?", with "No, exit" selected. That choice is the person's, so I did not make it, and no interactive session ran.
  - The person then said they had run the interactive check. When I looked, at 06:13 UTC on 14 Dec, the scratch project `/Users/Shared/once-probe/q1` held no `.probe/log.jsonl`, and Claude Code had no session recorded for that folder. So there is still no result. Either the session ran in another folder, where the probe does nothing because there is no `.probe/` folder, or it did not start.
- **Hook deny with permissions bypassed.** The safety check of the session I ran in refused to start that run.
- **Linux, an install from the marketplace, and compaction.**

## Changes proposed to the plan

The person accepted all nine on 14 Dec 2026, with two tweaks: for change 1, if several scoped rules match one call, one deny lists them all; for change 4, the plugin writes a `.gitignore` only inside `.claude/once/` and never touches the project's own. PLAN.md now holds them. The section is the one in PLAN.md that changed.

| # | Section | What the plan says | What the run showed | Proposed change |
|---|---|---|---|---|
| 1 | 6, PreToolUse step 5; 14 | A scoped reminder is added as context on the tool call | That context arrives after the tool ran | On Edit, Write and file-changing Bash, deny once per session with the rule's text; the same call sent again goes through. Keep plain context for Read. |
| 2 | 6, Stop | Block with a reason | A block is shown to the person as a "stop hook problem" | Test `additionalContext` on Stop in Step 2 and use it if it works; block only if it does not. Keep one nudge per turn, counted by the plugin itself. |
| 3 | 5.3 | Until an instruction-file edit is seen on disk, hooks deliver the entry | A new `CLAUDE.md` line or unscoped rule file does not load until the next session | Hooks keep delivering the entry until the session ends, not until the edit lands. |
| 4 | 5.1; 9 | Session state in `${CLAUDE_PLUGIN_DATA}`; the CLI uses `CLAUDE_PROJECT_DIR` | A command Claude runs gets neither variable | Keep session state in `<project>/.claude/once/.state/`, ignored by git through a `.gitignore` the plugin writes. The CLI finds the project by walking up from the working folder. |
| 5 | 6, PreToolUse matcher | `Bash\|Edit\|Write\|MultiEdit\|NotebookEdit\|Read` | There is no MultiEdit tool | Drop MultiEdit. |
| 6 | 11, Layer 3 | `ONCE_JOURNAL` makes the plugin log what it injected | `--include-hook-events` already shows every hook's output | Drop `ONCE_JOURNAL`; scenarios read the stream. |
| 7 | 11, Layer 3 | Scenarios build a throwaway project | Temp folders and the home folder both give wrong results | Scenario projects go in a folder outside both, set by one variable, `/Users/Shared/once-trials` by default on macOS. Run with `--permission-mode acceptEdits` and `--include-hook-events`. |
| 8 | 6, PreToolUse step 3 | The deny text is the rule, who, when and why | Claude Code puts "hook error:" in front of it | Start the text with "This is a project rule, not a fault:" so the model does not treat it as a broken hook. |
| 9 | 10 | Twelve platform facts "to confirm" | Confirmed by a run: hooks file shape and exec form, context on five events, deny and allow, PostToolUseFailure, Stop block, `bin/` on PATH, the variables hooks get | Mark them confirmed and point here. |

The points left open by the review before this step were ruled on the same day and are in PLAN.md too: strong cues only; a gate that matches on subject, not wording; automatic watch guards for rules already written in `CLAUDE.md`; the first break reminds and counts, the next attempt is denied; only `once` commands that add or read are auto-allowed; a "declined" state for proposals; a scrubber that fails closed; and a thin version of all six jobs first.
