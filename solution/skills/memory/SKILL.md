---
name: memory
description: Use when the person states a decision, a rule, a correction, a preference that should last, or how the project really works ("we use X not Y", "leave that alone until…", "from now on…", "Sam decided…"), or asks why something is the way it is. Explains how to record it with the `once` command and how to look it up.
---

# Recording what the project agreed

This project has a memory kept by the Once plugin. It is a set of small files in `.claude/once/`, written only by the `once` command, which is on PATH.

## When to record

Record in the same turn, before finishing, when the person:

- states a decision and its reason ("we use Postgres for the queue; Redis kept dropping jobs");
- states a rule ("named exports only", "leave `legacy/` alone until v2 is merged");
- corrects you in a way that should hold next time;
- says how the project really works ("tests need the database up first").

Do not record a one-off instruction for the current task, a question, or anything already on record.

## How to record

```
once remember "<one sentence, in the person's meaning>" --why "<the reason they gave>" --who "<who decided>" [--kind decision]
```

- `--kind decision` for a choice and its reason; the default is a rule.
- Say where a rule applies, so that it comes up only there and stays out of everything else:
  - `--paths 'api/**'` for a folder or a file type (`'*.sql'`);
  - `--topics release` for a task or a moment ("before any release…");
  - `--commands 'npm publish'` for a command. It is a regular expression; put it in single quotes.
  - A rule with none of these applies everywhere.
- Say when a temporary rule ends, so that it ends by itself and never becomes a permanent order:
  - `--until date:2026-12-18`, `--until merged:redesign` (a branch), `--until tag:v2.0`,
    `--until exists:<path>`, `--until gone:<path>`;
  - `--until manual:'the audit is over'` for anything a script cannot check. You will be asked about it.
- When the person says something on record is over: `once retire <id> --because "<reason>"`.
- `--who` is the person who decided, by name if they gave one. Leave it out when the person in the session decided.
- `--why` is their reason, in their words. If they gave none, leave it out; do not invent one.
- Never put a secret's value in a rule. Name it ("the Stripe key in `.env`"), never quote it.

If the message held nothing to record, `once skip` says so.

## When it is already written

`once remember` stops if something on the same subject is already on record or in an instruction file, and lists what it found. You decide, because you can read the meaning:

- It changes or repeats one of them: run the same command again with `--replaces <id or file:line>`. The old entry is ended and its line is replaced in place. Never add a second line that contradicts the first.
- It is a different matter: run it again with `--distinct`.

## Instruction files

Only a standing rule for the whole project gets a line in `CLAUDE.md`, one line. `once remember` prints the exact edit; make it with the Edit tool, in place, so the person sees and accepts the change. If they turn it down, `once decline <id>`: the rule still applies, and the edit is not proposed again.

Anything temporary, anything for one folder or task, and every decision stays out of instruction files. Once brings those up itself, at the moment they apply.

## Rules that are enforced

A reminder is a request; a block is a locked door. Use the door when the person forbids something precise, or has had to say it twice:

```
once remember "Leave legacy/ alone" --why "<reason>" --block --paths 'legacy/**' [--until merged:v2]
once remember "No force-pushing" --why "<reason>" --block --commands 'git\s+push\b.*(--force|-f\b)'
```

- `--block` needs `--paths` or `--commands`: a script has to know what to deny. Reads are never blocked.
- Prohibitions already written in `CLAUDE.md` or `.claude/rules/` are watched automatically: the first break goes through with a reminder and is counted, and the next attempt is denied.
- When the person has to repeat a rule that is on record: `once strike <id>`.
- When a call is denied, do not work around it. Tell the person what was denied and why. Only the person can lift a block: they type `once allow <id> --once` in their own message (or `once retire <id>` to end the rule), and only then do you run it, by itself and exactly as typed. Without that, `once retire`, `once guard` and `once allow` on a blocked entry are refused, in every permission mode.

## When a command fails

When a command fails because of how the project is set up (a script that is not there, a tool that is not installed, a service that has to be up first) and you find what works, record it, so that the next session does not fail the same way:

```
once learn --tried '<the command that failed>' --error '<the short error>' --works '<the command that works>'
```

If something has to run first, put the whole working sequence in `--works` (`'make db-up && make test'`). A failing test or a compile error is not a lesson: that is the work, not the setup.

## How to look things up

- `once why <words or a path>` shows what is on record, with who, when and why.
- `once list` shows everything in force.

Before changing or reversing something on record, tell the person who decided it, when and why, and ask.
