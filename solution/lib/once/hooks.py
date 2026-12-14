"""One function per hook event. Each takes the event's JSON and returns the JSON to print, or None for silence.

A hook must never break a session: run() catches everything, logs one line, prints nothing and returns 0.
"""
import json
import os
import re
import sys
import time

from . import audit, clean, guard, lessons, match, store, until
from .scrub import scrub

EDIT_TOOLS = ("Edit", "Write", "NotebookEdit")
# `once` commands that only add or read are approved by the hook. Anything that weakens a block is not.
AUTO_ALLOWED = {"remember", "learn", "strike", "skip", "decline", "why", "list", "show", "audit", "lint", "review",
                "doctor"}

# Strong cues only: phrases people use when they state something that should outlast the conversation.
CUES = re.compile(r"""(?ix)
    \b(?: from\ now\ on | going\ forward | from\ here\ on | hands\ off
      | leave\b[^.?!\n]{0,80}?\balone
      | we(?:'ve|\ have)?\ (?:agreed|settled)
      | (?<!not\ )(?<!n't\ )(?<!un)\b\w+\ decided\b
      | we\ (?:use|run|ship|deploy|write|keep|prefer)\b[^.?!\n]{0,80}?\b(?:not|instead\ of|rather\ than)\b
      | we(?:'ve|\ have)?\ (?:moved|switched|migrated)\ to | we\ no\ longer
      | remember\ (?:that|this) | keep\ in\ mind | for\ future\ reference
      | i(?:'ve|\ have)?\ (?:already\ )?told\ you | how\ many\ times
      | by\ the\ way | btw
      | (?:before|after)\ (?:any|every|each)\b
      | until\b[^.?!\n]{0,60}?\b(?:merged|released|shipped|done|finished|back|live|over|deployed|approved)\b
      | do(?:n't|\ not)\ ever
    )
    | (?:^|[.!?\n]\s*|,\s*|\band\s+|\bso\s+|\bplease\s+)(?:never(?!\ ?mind)|always)\b
""")


def context(event, text):
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}


def deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def allow(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                   "permissionDecisionReason": reason}}


def one_line(e, why=True, limit=220):
    """An entry on one line: text (who, when: why) [id]."""
    by = store.by_line(e)
    line = e.get("text", "")
    extra = by + ((": " if by else "") + e["why"] if why and e.get("why") else "")
    if extra:
        line += " (%s)" % extra
    if len(line) > limit:
        line = line[:limit - 1] + "…"
    if e.get("until"):
        line += " Applies %s." % until.describe(e["until"])
    return "%s [%s]" % (line, e["id"])


# ---- SessionStart ----

PROTOCOL = (
    "How this memory is kept: when the person states a decision, a rule, a correction, or how the project really "
    "works, it is recorded in the same turn with the `once` command, which is on PATH: "
    "once remember \"<one sentence>\" --why \"<the reason they gave>\" --who \"<the name of who decided, if one was given>\" "
    "[--kind decision]. A rule that belongs to one place is recorded with where it applies, so that it comes up "
    "only there: --paths 'api/**' for a folder or file type, --topics release for a task or moment, "
    "--commands 'npm publish' for a command (a regular expression, in single quotes). "
    "Anything temporary is recorded with when it ends, and then ends by itself: --until date:YYYY-MM-DD, "
    "merged:<branch>, tag:<name>, exists:<path>, gone:<path>, or manual:'<what has to happen>'. "
    "If `once remember` answers that something on the same subject is already written, the same command is run "
    "again with --replaces <id or file:line> when the new sentence changes or repeats it, or --distinct when it "
    "is a different matter. An edit it proposes for an instruction file is made with the Edit tool, in place. "
    "A prohibition on a folder or a command (\"leave X alone\", \"never run Y\", \"stop doing Z, I have told "
    "you\") is recorded with --block and --paths or --commands: the action is then denied, not asked about again. "
    "When the person has to repeat a rule already on record, `once strike <id>` counts it. A denied action is "
    "opened only by the person, for one action: they type `once allow <id> --once` in their own message, and only "
    "then is it run, exactly as typed. Until they do, the person is told what was denied and why. "
    "When a command fails because of how the project is set up and another one works, that is recorded with: "
    "once learn --tried '<what failed>' --error '<short error>' --works '<what works>'. "
    "When the person says something on record is over, `once retire <id> --because \"<reason>\"` ends it; for a "
    "blocked entry their message has to name `once retire <id>` itself. "
    "`once why <words or path>` shows what is on record with who, when and why. Before "
    "changing or reversing something on record, the person is told who decided it and why.")


def digest(root, session):
    entries = until.end_what_is_over(root)
    lines = ["[once] This project has a memory, kept by the Once plugin in .claude/once/: %d on record." % len(entries)]
    clean.sync(root)
    guard.adopt(root)  # prohibitions written in instruction files get a watch guard, with no command
    entries = [e for e in store.load_entries(root) if e.get("kind") != "lesson"]
    scoped = [e for e in entries if match.is_scoped(e)]
    entries = [e for e in entries if not match.is_scoped(e)]  # a scoped entry never enters the digest
    # A rule whose line is in an instruction file is already loaded from there. It is not said twice.
    entries = [e for e in entries if (e.get("home") or {}).get("state") != "applied"]
    rules = [e for e in entries if e.get("kind") == "rule"]
    decisions = [e for e in entries if e.get("kind") == "decision"]
    if rules:
        lines.append("Rules in force:")
        lines += [" - " + one_line(e) for e in rules[-10:]]
    if decisions:
        lines.append("Decisions on record:")
        lines += [" - " + one_line(e) for e in decisions[-8:]]
    if scoped:
        lines.append("%d more apply only in their own folder, task or command, and come up there." % len(scoped))
    learnt = lessons.lessons(root)
    if learnt:
        lines.append("How this project really works, learnt from commands that failed:")
        lines += [" - " + lessons.one_line(e) for e in learnt[-6:]]
    ended = [e for e in store.load_entries(root, "ended") if e.get("announced") is False]
    if ended:
        lines.append("Ended since the last session, and no longer in force:")
        for e in ended:  # announced once
            lines.append(" - \"%s\" ended: %s." % (e.get("text", ""), e.get("ended_because")))
            e["announced"] = True
            store.save_entry(root, e)
    asked = [e for e in entries if (e.get("until") or {}).get("type") == "manual"]
    if asked:
        lines.append("These end on something only the person knows; when it comes up, ask, and retire what is over:")
        lines += [" - [%s] %s" % (e["id"], until.describe(e["until"])) for e in asked[:5]]
    stale = audit.stale(root)
    session["stale_told"] = sorted({s["file"] + ":" + s["ref"] for s in stale})
    if stale:
        lines.append("Instruction lines that no longer match the code. They mislead every session until fixed, so "
                     "each is fixed in this session by changing that one line in place with the Edit tool (the "
                     "person sees the change), whatever else the task is:")
        lines += [" - " + audit.describe(s) for s in stale[:8]]
    lines.append(PROTOCOL)
    return "\n".join(lines)[:6000]


def session_start(d, root):
    sid = d.get("session_id", "")
    session = store.load_session(root, sid)
    session.setdefault("started", time.time())
    if d.get("source") == "compact":
        session["shown"], session["held"] = [], []  # reminders may fire again after compaction
        session["instructions_given"] = False
    store.prune_state(root)
    text = digest(root, session)
    store.save_session(root, sid, session)
    return context("SessionStart", text)


# ---- InstructionsLoaded ----

def instructions_loaded(d, root):
    """Claude Code loaded an instruction file. Only noted: user_prompt() uses it to see what was not loaded."""
    path = d.get("file_path") or ""
    full, base = os.path.realpath(path), os.path.realpath(root)
    if path and full.startswith(base + os.sep):
        store.note_loaded(root, d.get("session_id", ""), os.path.relpath(full, base).replace(os.sep, "/"))
    return None


def rules_not_loaded(root, sid):
    """The rules of instruction files that should be in this session and are not.

    A session can be started without the project's instruction files (--setting-sources ""). Then a rule that
    lives in CLAUDE.md would reach Claude from nowhere, so it is given here, once."""
    missing = [rel for rel in store.startup_files(root) if rel not in store.loaded_files(root, sid)]
    by_file = {}
    for rel, _, line in clean.rule_lines(root):
        rel = rel.replace(os.sep, "/")
        if rel in missing:
            by_file.setdefault(rel, []).append(scrub(line, root)[0])
    if not by_file:
        return None
    out = ["[once] This project's instruction files were not loaded into this session, so what they say is given "
           "here, once. It is in force, exactly as if the files had been loaded:"]
    for rel, lines in by_file.items():
        out.append("From %s:" % rel)
        out += ["   " + line for line in lines]
    text = "\n".join(out)
    if len(text) > 5000:
        text = text[:5000].rsplit("\n", 1)[0] + "\n   (there is more: read %s before changing anything)" % ", ".join(by_file)
    return text


# ---- UserPromptSubmit ----

def recall(root, session, prompt):
    """Entries the prompt is about, best first, at most three."""
    keys = match.keywords(prompt)
    scored = [(10 if match.named_in(e, prompt) else 0, e) if match.is_scoped(e) else (match.about(keys, e), e)
              for e in until.end_what_is_over(root)]  # a scoped entry comes up only when its topic or path is named
    scored = sorted((s for s in scored if s[0]), key=lambda s: -s[0])[:3]
    return [e for _, e in scored]


def user_prompt(d, root):
    sid, prompt = d.get("session_id", ""), d.get("prompt", "") or ""
    session = store.load_session(root, sid)
    cue = CUES.search(prompt)
    session["prompt_at"] = time.time()
    session["cue"] = cue.group(0).strip()[:60] if cue else None
    session["nudged"] = False
    shared = store.load_shared(root)
    shared["last_prompt"] = time.time()
    guard.note_said(shared, prompt)  # only the person's own words can lift a block
    store.save_shared(root, shared)
    parts = []
    if not session.get("instructions_given"):
        session["instructions_given"] = True
        unloaded = rules_not_loaded(root, sid)
        if unloaded:
            parts.append(unloaded)
    hits = recall(root, session, prompt)
    if hits:
        parts.append("[once] On record and relevant to this message:\n" + "\n".join(
            " - " + one_line(e, limit=500) for e in hits))
        session["shown"] = sorted(set(session["shown"]) | {e["id"] for e in hits})
    if cue:
        parts.append("[once] This message may state a standing rule, a decision or a fact about the project "
                     "(\"%s\"). If it does, it is recorded in this turn with `once remember`; if it does not, "
                     "`once skip` says so." % session["cue"])
    store.save_session(root, sid, session)
    return context("UserPromptSubmit", "\n".join(parts)) if parts else None


# ---- PreToolUse ----

def plain_once(command):
    """The arguments of a Bash command that is exactly one plain `once ...` call, else None.

    Plain means nothing the shell would act on: no operators, no substitution, no redirection, no second line."""
    out, word, quote, started = [], "", None, False
    for c in command.strip():
        if quote == "'":
            if c == "'":
                quote = None
            else:
                word += c
        elif quote == '"':
            if c == '"':
                quote = None
            elif c in "$`\\":
                return None
            else:
                word += c
        elif c in "'\"":
            quote, started = c, True
        elif c in " \t":
            if started:
                out.append(word)
            word, started = "", False
        elif c in ";&|<>$`\\\n(){}*?~#!":
            return None
        else:
            word += c
            started = True
    if quote:
        return None
    if started:
        out.append(word)
    if out and os.path.basename(out[0]) == "once":
        return out[1:]
    return None


def tool_call(d, root):
    """What a tool call touches: its tool, command, and file path relative to the project (None if outside)."""
    ti = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
    path = ti.get("file_path") or ti.get("notebook_path") or ""
    rel = None
    if path:
        full = os.path.realpath(path if os.path.isabs(path) else os.path.join(d.get("cwd") or root, path))
        base = os.path.realpath(root)
        if full == base or full.startswith(base + os.sep):
            rel = os.path.relpath(full, base).replace(os.sep, "/")
    new_text = "\n".join(str(ti.get(k, "")) for k in ("content", "new_string", "new_source"))
    return {"tool": d.get("tool_name", ""), "command": ti.get("command", "") or "", "rel": rel, "new_text": new_text,
            "cwd": d.get("cwd") or root}


def lifts(call, root):
    """Only the person lifts a block: deny retire, guard and allow on a blocked entry unless their last message
    names that command and that id. Runs first, and does not depend on the permission mode."""
    if call["tool"] != "Bash" or "once" not in call["command"]:
        return None
    kind, e = guard.lift_in(call["command"], plain_once(call["command"]), root)
    if not e:
        return None
    if kind == "wrapped":
        return deny("This is a project rule, not a fault: " + guard.refusal("allow", e) + " When they have, the "
                    "command is run by itself, exactly as they typed it, not inside another command.")
    problem = guard.lift_refused(root, kind, e)
    return deny("This is a project rule, not a fault: " + problem) if problem else None


def own_cli(call, root):
    """Approve the plugin's own commands that only add or read, so recording never needs a permission prompt."""
    args = plain_once(call["command"]) if call["tool"] == "Bash" else None
    if not args or args[0] not in AUTO_ALLOWED:
        return None  # retire, allow, guard: the person sees the normal permission prompt
    if "--replaces" in args:
        for ident in args[args.index("--replaces") + 1:]:
            if ident.startswith("-"):
                break
            old = store.find_entry(root, ident)
            if old and old.get("mode") in ("block", "watch"):
                return None  # replacing a guarded rule would weaken a block
    return allow("a `once` command that only adds or reads")


def protect_store(call, root):
    """Entries are changed through the `once` command, never by hand, so a block cannot be edited away."""
    by_hand = call["tool"] in EDIT_TOOLS and call["rel"] and call["rel"].startswith(".claude/once/")
    by_shell = (call["tool"] == "Bash" and ".claude/once" in call["command"] and match.changes_files(call)
                and plain_once(call["command"]) is None)
    if by_hand or by_shell:
        return deny("This is a project rule, not a fault: files in .claude/once/ are kept by the `once` command. "
                    "Use `once remember` to add and `once list` to read.")
    return None


def secret_shield(call, root):
    """No secret goes into an instruction file."""
    if call["tool"] in EDIT_TOOLS and call["rel"] and store.is_instruction_file(root, call["rel"]):
        if scrub(call["new_text"], root)[1]:
            return deny("This is a project rule, not a fault: this text looks like it holds a secret (a key, a "
                        "token, a password or an .env value). Instruction files are kept between sessions, so "
                        "refer to the secret by its name, never its value.")
    return None


def scoped_reminders(call, root, session):
    """Rules whose folder, file type or command this call falls under, once per session.

    Context from this hook reaches Claude only after the tool has run. So a read gets the rules as context, and a
    call that changes something is denied once with the rules' text; the same call sent again goes through."""
    due = [e for e in until.end_what_is_over(root)
           if e.get("mode") in ("remind", "note") and e["id"] not in session["shown"]
           and match.in_scope(e, call, root)]
    if not due:
        return None
    session["shown"] = sorted(set(session["shown"]) | {e["id"] for e in due})
    session["dirty"] = True
    rules = "\n".join(" - " + one_line(e, limit=500) for e in due)
    rules_due = [e for e in due if e.get("mode") == "remind"]  # a decision is told, never held
    if rules_due and (match.changes_files(call) or any(match.in_scope(e, call, root) == "command" for e in due)):
        return deny("This is a project rule, not a fault. %s here:\n%s\nShown once per session. If what you are "
                    "doing follows %s, send the same call again."
                    % ("This rule applies" if len(due) == 1 else "These rules apply", rules,
                       "it" if len(due) == 1 else "them"))
    return context("PreToolUse", "[once] On record for this part of the project:\n" + rules)


def guards(call, root, session):
    """Deny what a block forbids. Let the first break of a watched rule through, with a reminder, and count it."""
    verdict, e = guard.check(call, root, until.end_what_is_over(root))
    if verdict == "deny":
        because = ("it was broken before" if e.get("strikes") else "the person stated it as a prohibition")
        return deny("This is a project rule, not a fault: %s It is blocked because %s. Do not work around it: only "
                    "the person can lift this, for one action: they type `once allow %s --once` in their own "
                    "message. Tell them what was denied and why, and stop there."
                    % (one_line(e, limit=500), because, e["id"]))
    if verdict == "warn":
        return context("PreToolUse", "[once] That call broke a written rule: %s It went through this once and was "
                       "counted. The next attempt will be denied. If the person did not ask for this change, undo "
                       "it and tell them." % one_line(e, limit=500))
    return None


def known_bad_command(call, root, session):
    """A command a lesson says fails here is held once, with the command that works."""
    if call["tool"] != "Bash":
        return None
    for e in lessons.lessons(root):
        if lessons.runs(call["command"], e.get("tried")) and e["id"] not in session["held"]:
            session["held"].append(e["id"])
            session["dirty"] = True
            return deny("This is a project rule, not a fault: %s. If you have reason to think that changed, send "
                        "the same command again and it will run." % lessons.one_line(e))
    return None


PRE_TOOL_STEPS = [lifts, own_cli, protect_store, secret_shield, guards, known_bad_command, scoped_reminders]


def pre_tool(d, root):
    call = tool_call(d, root)
    sid = d.get("session_id", "")
    session = store.load_session(root, sid)
    out = None
    for step in PRE_TOOL_STEPS:
        out = step(call, root, session) if step.__code__.co_argcount == 3 else step(call, root)
        if out:
            break
    if session.pop("dirty", False):
        store.save_session(root, sid, session)
    return out


# ---- PostToolUse ----

MOVES_FILES = re.compile(r"\b(?:mv|rm|rmdir)\b|\bgit\s+(?:mv|rm)\b")


def post_tool(d, root):
    """After an instruction file changed: check it is still clean. After files moved: say which lines went stale."""
    call = tool_call(d, root)
    if call["tool"] in EDIT_TOOLS and call["rel"] and store.is_instruction_file(root, call["rel"]):
        problems = clean.sync(root) + clean.lint(root)
        if problems:
            return context("PostToolUse", "[once] After that edit, the instruction files need one more look:\n"
                           + "\n".join(" - " + p for p in problems[:8]))
        return None
    if call["tool"] == "Bash":
        learnt = after_success(call, root, d)
        if learnt:
            return learnt
    if not (call["tool"] == "Bash" and MOVES_FILES.search(call["command"])):
        return None
    sid = d.get("session_id", "")
    session = store.load_session(root, sid)
    told = set(session.get("stale_told") or [])
    fresh = [s for s in audit.stale(root) if s["file"] + ":" + s["ref"] not in told]
    if not fresh:
        return None
    session["stale_told"] = sorted(told | {s["file"] + ":" + s["ref"] for s in fresh})
    store.save_session(root, sid, session)
    return context("PostToolUse", "[once] After that change, these instruction lines no longer match the code. "
                   "Each is fixed by changing that one line in place, with the Edit tool:\n"
                   + "\n".join(" - " + audit.describe(s) for s in fresh[:8]))


def after_success(call, root, d):
    """A Bash command worked. If a lesson said it fails, the lesson is over. If something failed on setup just
    before, this may be the command that works instead."""
    command = call["command"]
    for e in lessons.lessons(root):
        if lessons.runs(command, e.get("tried")):
            store.end_entry(root, e, "`%s` ran without failing" % e.get("tried"))
    if lessons.is_everyday(command) or plain_once(command) is not None:
        return None
    sid = d.get("session_id", "")
    session = store.load_session(root, sid)
    open_failures = [f for f in session["failures"] if not f.get("works") and not lessons.runs(command, f["command"])]
    if not open_failures:
        return None
    for f in open_failures:
        f["works"] = (lessons.main_step(command) or lessons.normal(command))[:300]
    store.save_session(root, sid, session)
    f = open_failures[-1]
    return context("PostToolUse", "[once] Earlier in this session `%s` failed on the project's setup (%s), and "
                   "`%s` has now worked. If that is what works instead, or what has to run first, it is recorded "
                   "so that the next session does not fail the same way: once learn --tried '%s' --error '%s' "
                   "--works '<what works>'. If the two are unrelated, nothing is recorded."
                   % (f["command"], f["error"], f["works"], f["command"], f["error"].replace("'", "")))


def post_tool_failure(d, root):
    """A Bash command failed. Only failures of the project's setup are kept, for this session only."""
    call = tool_call(d, root)
    if call["tool"] != "Bash" or d.get("is_interrupt") or plain_once(call["command"]) is not None:
        return None
    error = lessons.setup_failure(d.get("error") or "")
    if not error:
        return None
    if any(lessons.runs(call["command"], e.get("tried")) for e in lessons.lessons(root)):
        return None  # already known
    sid = d.get("session_id", "")
    session = store.load_session(root, sid)
    command = lessons.main_step(call["command"])[:300]
    if not command:
        return None  # only everyday commands (ls, cat, grep): nothing about the setup to learn
    first = not session["failures"]
    if not any(f["command"] == command for f in session["failures"]):
        session["failures"].append({"command": command, "error": error, "at": time.time()})
        store.save_session(root, sid, session)
    if first:
        return context("PostToolUseFailure", "[once] That looks like a failure of the project's setup, not of the "
                       "work. When the command that works is found, it is recorded with: once learn --tried "
                       "'<what failed>' --error '<short error>' --works '<what works>'.")
    return None


# ---- Stop ----

def recorded_since(root, when):
    for status in ("active", "ended"):
        for e in store.load_entries(root, status):
            try:
                if os.path.getmtime(e["_path"]) >= when - 1:
                    return True
            except OSError:
                pass
    return store.load_shared(root).get("skip_at", 0) >= when - 1


def unrecorded_cue(root, session):
    if session.get("cue") and not recorded_since(root, session.get("prompt_at", 0)):
        return ("the person's last message read like a standing rule, a decision or a fact about the project "
                "(\"%s\") and nothing was recorded. If it was one, it is recorded with: once remember "
                "\"<one sentence>\" --why \"<reason>\" --who \"<who decided>\". If it was not, `once skip` says so."
                % session["cue"])
    return None


def stale_left(root, session):
    """Stale instruction lines that were flagged this session and are still there. Asked about once per session."""
    if session.get("stale_asked") or not session.get("stale_told"):
        return None
    left = [s for s in audit.stale(root) if s["file"] + ":" + s["ref"] in session["stale_told"]]
    if not left:
        return None
    session["stale_asked"] = True
    return ("these instruction lines still do not match the code: %s Each is fixed by changing that one line in "
            "place with the Edit tool; if the person would rather keep a line, say so and leave it."
            % " ".join(audit.describe(s) for s in left[:5]))


def proposal_waiting(root, session):
    """An instruction-file edit proposed in this session that was neither made nor turned down. Asked once each."""
    clean.sync(root)
    asked = set(session.get("proposals_asked") or [])
    waiting = []
    for e in store.load_entries(root):
        try:
            recent = os.path.getmtime(e["_path"]) >= session.get("started", 0)
        except OSError:
            recent = False
        if recent and e["id"] not in asked and clean.proposal(e):
            waiting.append(e)
    if not waiting:
        return None
    session["proposals_asked"] = sorted(asked | {e["id"] for e in waiting})
    return "an edit to an instruction file was proposed and not made. " + " ".join(clean.proposal(e) for e in waiting[:3])


def unrecorded_lesson(root, session):
    """A setup failure was followed by a command that worked, and no lesson was recorded. Asked once each."""
    known = lessons.lessons(root)
    left = [f for f in session["failures"] if f.get("works") and not f.get("asked")
            and not any(lessons.runs(f["command"], e.get("tried")) for e in known)]
    for f in session["failures"]:
        if f.get("works"):
            f["asked"] = True
    if not left:
        return None
    f = left[-1]
    return ("`%s` failed on the project's setup (%s) and `%s` then worked, and no lesson was recorded. If that is "
            "what works instead, record it so the next session does not fail the same way: once learn --tried '%s' "
            "--error '%s' --works '<what works>'." % (f["command"], f["error"], f["works"], f["command"],
                                                      f["error"].replace("'", "")))


STOP_CHECKS = [unrecorded_cue, unrecorded_lesson, stale_left, proposal_waiting]


def stop(d, root):
    if d.get("stop_hook_active"):
        return None
    sid = d.get("session_id", "")
    session = store.load_session(root, sid)
    if session.get("nudged"):
        return None  # at most one nudge per turn, counted here and not only by Claude Code
    reasons = [r for r in (check(root, session) for check in STOP_CHECKS) if r]
    if not reasons:
        store.save_session(root, sid, session)  # the checks mark what they have asked about
        return None
    session["nudged"] = True
    store.save_session(root, sid, session)
    return context("Stop", "[once] Before this turn ends: " + " Also: ".join(reasons))


# ---- SessionEnd ----

def session_end(d, root):
    try:
        os.remove(store.session_path(root, d.get("session_id", "")))
    except OSError:
        pass
    return None


HANDLERS = {"SessionStart": session_start, "InstructionsLoaded": instructions_loaded,
            "UserPromptSubmit": user_prompt, "PreToolUse": pre_tool,
            "PostToolUse": post_tool, "PostToolUseFailure": post_tool_failure, "Stop": stop,
            "SessionEnd": session_end}


def run(event):
    root = None
    try:
        d = json.load(sys.stdin)
        root = store.find_root(d.get("cwd"))
        handler = HANDLERS.get(event)
        out = handler(d, root) if handler else None
        if out:
            sys.stdout.write(json.dumps(out))
    except Exception as ex:  # never break a session
        if root:
            store.log(root, "%s failed: %s: %s" % (event, type(ex).__name__, ex))
    return 0
