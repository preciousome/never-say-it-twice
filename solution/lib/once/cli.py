"""The `once` command line. Every command prints short plain text for Claude to read."""
import argparse
import os
import sys
import time

from . import audit, clean, guard, hooks, lessons, match, store, until


def fail(message):
    sys.stderr.write("once: %s\n" % message)
    return 1


def show(e):
    if e.get("kind") == "lesson":
        return "[%s] lesson, %s: %s" % (e["id"], e.get("status"), lessons.one_line(e))
    lines = ["[%s] %s" % (e["id"], e.get("text", ""))]
    lines.append("    %s, %s; decided by %s on %s" % (e.get("kind"), e.get("status"), e.get("who") or "unknown",
                                                    e.get("when")))
    if e.get("mode") in ("block", "watch") and e.get("status") == "active":
        lines.append("    %s" % ("blocked: a matching edit or command is denied" if e["mode"] == "block" else
                                 "watched: the first break is counted, the next attempt is denied"))
    if e.get("why"):
        lines.append("    why: " + e["why"])
    if match.is_scoped(e):
        lines.append("    applies only to: " + "; ".join("%s %s" % (k, ", ".join(v)) for k, v in match.scope_of(e).items() if v))
    if e.get("until") and e.get("status") != "ended":
        lines.append("    applies " + until.describe(e["until"]))
    if e.get("status") == "ended":
        lines.append("    ended %s: %s" % (e.get("ended_on"), e.get("ended_because")))
    return "\n".join(lines)


def cmd_remember(a, root):
    text = " ".join(a.text.split())
    if not text:
        return fail("give the rule or decision as one sentence")
    scope = {"paths": a.paths or [], "commands": a.commands or [], "topics": a.topics or []}
    if a.block and not (scope["paths"] or scope["commands"]):
        return fail("--block needs to know what to deny: add --paths <glob> or --commands '<regex>'")
    replaced = [store.find_entry(root, r) for r in a.replaces or [] if ":" not in r]
    if None in replaced:
        return fail("--replaces names an id that is not on record")
    for r in replaced:
        problem = guard.by_claude() and guard.lift_refused(root, "retire", r)
        if problem:
            return fail(problem)
    found = clean.clashes(root, text, scope, skip_ids=[r["id"] for r in replaced])
    found = [f for f in found if f[0] not in (a.replaces or [])]
    if found and not a.distinct and not a.replaces:
        print("Not recorded yet: this is about the same subject as something already written.")
        for label, shown, subject in found:
            print("  %-14s %s   <- %s" % ("[%s]" % label if ":" not in label else label, shown, subject))
        print("If the new sentence changes or repeats one of these, run the same command again with "
              "--replaces <id or file:line>: the old one is ended and its line is replaced in place, not added to. "
              "If it is a different matter, run it again with --distinct.")
        return 1
    e = {"id": store.new_id(root, text), "kind": a.kind, "status": "active",
         "who": a.who or store.git(root, "config", "user.name") or "the person in the session",
         "recorded_by": store.git(root, "config", "user.name") or None, "when": store.today(),
         "scope": scope,
         "until": until.parse(a.until, root) if a.until else None,
         "mode": "block" if a.block else "note" if a.kind == "decision" else "remind", "strikes": 0,
         "source": "said",
         "text": text, "why": " ".join((a.why or "").split())}
    # Where the rule lives. Only a standing rule for the whole project gets a line in CLAUDE.md; anything that is
    # temporary, scoped or a decision stays out of instruction files, and the hooks bring it up.
    if a.block:
        e["kind"] = "rule"
    standing = e["kind"] == "rule" and not a.until and not match.is_scoped(e)
    old_file = old_line = None
    for r in a.replaces or []:
        if ":" in r:
            if clean.line_at(root, r) is None:
                return fail("--replaces %s: there is no such line" % r)
            old_file, old_line = r.rpartition(":")[0], clean.line_at(root, r)
    for r in replaced:
        home = r.get("home") or {}
        if home.get("state") == "applied" and not old_line:
            old_file, old_line = home.get("file"), home.get("text")
        store.end_entry(root, r, "replaced by [%s]" % e["id"])
        r["announced"] = True
        store.save_entry(root, r)
    if replaced:
        e["replaces"] = [r["id"] for r in replaced]
    if old_line is not None:
        e["home"] = {"file": old_file, "old": old_line, "text": "- " + text if standing else None, "state": "pending"}
    elif standing:
        target = "CLAUDE.md"
        e["home"] = {"file": target, "text": "- " + text, "state": "pending",
                     "create": not os.path.exists(os.path.join(root, target))}
    e = store.save_entry(root, e)
    print("Recorded [%s]: %s" % (e["id"], e["text"]))
    print("  %s, by %s on %s%s" % (e["kind"], e["who"], e["when"], "; why: " + e["why"] if e["why"] else ""))
    if match.is_scoped(e):
        s = match.scope_of(e)
        print("  applies only to: " + "; ".join("%s %s" % (k, ", ".join(v)) for k, v in s.items() if v))
    if e["mode"] == "block":
        print("  blocked: a matching edit or command is denied from now on. Only the person lifts it: they type "
              "`once allow %s --once` in their own message." % e["id"])
    if e.get("until"):
        print("  applies %s%s" % (until.describe(e["until"]), "" if e["until"]["type"] != "manual" else
                                  " (this cannot be checked by script; `once retire %s` ends it)" % e["id"]))
    for r in replaced:
        print("  ended [%s]: %s" % (r["id"], r["text"]))
    if clean.proposal(e):
        print(clean.proposal(e))
    if "[secret removed]" in e["text"] + e["why"]:
        print("  A secret was removed before saving. Refer to secrets by name, never by value.")
    return 0


def cmd_why(a, root):
    query = " ".join(a.words)
    keys = match.keywords(query)
    found = []
    as_path = os.path.relpath(os.path.realpath(query), os.path.realpath(root)).replace(os.sep, "/") if a.words and len(a.words) == 1 else ""
    for status in ("active", "ended"):
        for e in store.load_entries(root, status):
            score = len(keys & match.keywords(e.get("text", "") + " " + e.get("why", ""))) + (5 if e["id"] == query else 0)
            if as_path and not as_path.startswith("..") and match.path_match(match.scope_of(e)["paths"], as_path):
                score += 10  # `once why <file>`: every entry that covers this file
            if match.named_in(e, query):
                score += 3
            if score:
                found.append((score, e))
    if not found:
        print("Nothing on record about that.")
        return 0
    for _, e in sorted(found, key=lambda f: -f[0])[:8]:
        print(show(e))
    return 0


def cmd_list(a, root):
    entries = store.load_entries(root) + (store.load_entries(root, "ended") if a.all else [])
    if not entries:
        print("Nothing on record yet.")
    for e in entries:
        print(show(e))
    return 0


def cmd_show(a, root):
    e = store.find_entry(root, a.id)
    if not e:
        return fail("no entry with id %s" % a.id)
    print(show(e))
    return 0


def cmd_retire(a, root):
    e = store.find_entry(root, a.id)
    if not e or e.get("status") != "active":
        return fail("no entry in force with id %s" % a.id)
    problem = guard.by_claude() and guard.lift_refused(root, "retire", e)
    if problem:
        return fail(problem)
    store.end_entry(root, e, a.because or "retired by the person")
    e["announced"] = True
    store.save_entry(root, e)
    print("Ended [%s]: %s" % (e["id"], e["text"]))
    return 0


def cmd_audit(a, root):
    live = until.end_what_is_over(root)
    for e in store.load_entries(root, "ended"):
        if e.get("announced") is False:
            print("Ended: \"%s\" (%s)" % (e["text"], e.get("ended_because")))
    for e in live:
        if (e.get("until") or {}).get("type") == "manual":
            print("Ask the person: is [%s] over? It applies %s." % (e["id"], until.describe(e["until"])))
    found = audit.stale(root)
    for item in found:
        print("Stale: " + audit.describe(item))
    if not found:
        print("No stale references in the instruction files.")
    return 0


def cmd_strike(a, root):
    e = store.find_entry(root, a.id)
    if not e or e.get("status") != "active":
        return fail("no entry in force with id %s" % a.id)
    e["strikes"] = int(e.get("strikes") or 0) + 1
    if guard.guardable(e):
        e["mode"] = "block"
        store.save_entry(root, e)
        print("Counted. [%s] is now blocked: a matching edit or command is denied." % e["id"])
    else:
        store.save_entry(root, e)
        print("Counted (%d). [%s] names no folder or command, so a script cannot deny it yet. To block it, say what "
              "to deny: once guard %s --paths <glob> or --commands '<regex>'." % (e["strikes"], e["id"], e["id"]))
    return 0


def cmd_guard(a, root):
    e = store.find_entry(root, a.id)
    if not e or e.get("status") != "active":
        return fail("no entry in force with id %s" % a.id)
    problem = guard.by_claude() and guard.lift_refused(root, "guard", e)
    if problem:
        return fail(problem)
    was_blocked = e.get("mode") == "block"
    scope = match.scope_of(e)
    scope["paths"] = a.paths or scope["paths"]
    scope["commands"] = a.commands or scope["commands"]
    if not (scope["paths"] or scope["commands"]):
        return fail("say what to deny: --paths <glob> or --commands '<regex>'")
    e["scope"], e["mode"] = scope, "watch" if a.watch else "block"
    store.save_entry(root, e)
    if was_blocked:
        guard.lift_used(root, "guard", e)
    print("[%s] is now %s for: %s" % (e["id"], "watched" if a.watch else "blocked", "; ".join(
        "%s %s" % (k, ", ".join(v)) for k, v in scope.items() if v)))
    return 0


def cmd_allow(a, root):
    e = store.find_entry(root, a.id)
    if not e or e.get("status") != "active":
        return fail("no entry in force with id %s" % a.id)
    problem = (guard.by_claude() and guard.lift_refused(root, "allow", e)) or guard.allow_once(root, e)
    if problem:
        return fail(problem)
    guard.lift_used(root, "allow", e)
    print("[%s] is open for one action, then closed again." % e["id"])
    return 0


def cmd_learn(a, root):
    tried, works = lessons.main_step(a.tried) or lessons.normal(a.tried), lessons.normal(a.works)
    if not tried or not works or tried == works:
        return fail("give the command that failed and a different one that works")
    for old in lessons.lessons(root):
        if lessons.normal(old.get("tried")) == tried:
            store.end_entry(root, old, "replaced by a newer lesson")
            old["announced"] = True
            store.save_entry(root, old)
    error = " ".join((a.error or "").split())[:160]
    e = {"id": store.new_id(root, tried), "kind": "lesson", "status": "active", "who": "learnt from a failure",
         "when": store.today(), "mode": "hold", "strikes": 0, "source": "failure", "tried": tried, "error": error,
         "works": works, "text": "`%s` fails here; use `%s`." % (tried, works), "why": " ".join((a.why or error).split())}
    e = store.save_entry(root, e)
    print("Learnt [%s]: %s" % (e["id"], lessons.one_line(e)))
    for rel, number, line in clean.rule_lines(root):
        if tried in line:
            print("%s:%d still tells sessions to use `%s`:\n    %s\nProposed edit, to make with the Edit tool so the "
                  "person sees it: change that line in place so that it names `%s`." % (rel, number, tried, line, works))
    return 0


def cmd_decline(a, root):
    e = store.find_entry(root, a.id)
    if not e or (e.get("home") or {}).get("state") != "pending":
        return fail("no proposed edit is waiting for id %s" % a.id)
    e["home"]["state"] = "declined"
    store.save_entry(root, e)
    print("Noted: the edit for [%s] was turned down. The rule still applies; Once brings it up itself, and the "
          "edit is not proposed again." % e["id"])
    return 0


def cmd_lint(a, root):
    problems = clean.sync(root) + clean.lint(root)
    for problem in problems:
        print(problem)
    if not problems:
        print("The instruction files are clean: no duplicates, no two lines on one subject, none too long.")
    return 0


def cmd_review(a, root):
    cmd_audit(a, root)
    cmd_lint(a, root)
    for e in store.load_entries(root):
        if clean.proposal(e):
            print(clean.proposal(e))
    return 0


def cmd_skip(a, root):
    shared = store.load_shared(root)
    shared["skip_at"] = time.time()
    store.save_shared(root, shared)
    print("Noted: nothing to record from the last message.")
    return 0


def cmd_doctor(a, root):
    print("project: %s" % root)
    print("python:  %s" % sys.version.split()[0])
    print("git:     %s" % ("yes" if store.git(root, "rev-parse", "--git-dir") else "no (git-based end conditions are asked, not checked)"))
    print("store:   %d in force, %d ended" % (len(store.load_entries(root)), len(store.load_entries(root, "ended"))))
    log = store.store_dir(root, ".state", "once.log")
    if os.path.exists(log):
        with open(log) as f:
            tail = f.read().splitlines()[-5:]
        print("last log lines:\n  " + "\n  ".join(tail))
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="once", description="Once: a project memory for Claude Code.")
    sub = p.add_subparsers(dest="command")
    r = sub.add_parser("remember", help="record a rule or a decision, with who and why")
    r.add_argument("text")
    r.add_argument("--why", default="", help="the reason the person gave")
    r.add_argument("--who", default="", help="who decided it")
    r.add_argument("--kind", choices=["rule", "decision"], default="rule")
    r.add_argument("--paths", nargs="+", metavar="GLOB", help="only for these folders or files, e.g. 'api/**'")
    r.add_argument("--commands", nargs="+", metavar="REGEX", help="only for Bash commands matching this")
    r.add_argument("--topics", nargs="+", metavar="WORD", help="only when the task names this, e.g. release")
    r.add_argument("--replaces", nargs="+", metavar="ID_OR_FILE:LINE", help="what this changes or repeats")
    r.add_argument("--distinct", action="store_true", help="it is a different matter from what was found")
    r.add_argument("--block", action="store_true", help="deny a matching edit or command (needs --paths or --commands)")
    r.add_argument("--until", metavar="CONDITION", help="date:YYYY-MM-DD | merged:<branch> | tag:<name> | "
                   "exists:<path> | gone:<path> | manual:<what has to happen>")
    r.set_defaults(fn=cmd_remember)
    w = sub.add_parser("why", help="what is on record about these words or this path")
    w.add_argument("words", nargs="+")
    w.set_defaults(fn=cmd_why)
    ls = sub.add_parser("list", help="everything in force (--all: also what ended)")
    ls.add_argument("--all", action="store_true")
    ls.set_defaults(fn=cmd_list)
    s = sub.add_parser("show", help="one entry")
    s.add_argument("id")
    s.set_defaults(fn=cmd_show)
    t = sub.add_parser("retire", help="end an entry that is over")
    t.add_argument("id")
    t.add_argument("--because", default="")
    t.set_defaults(fn=cmd_retire)
    sub.add_parser("audit", help="end what is over; list stale references").set_defaults(fn=cmd_audit)
    st = sub.add_parser("strike", help="the person had to repeat this rule: count it, and block it if possible")
    st.add_argument("id")
    st.set_defaults(fn=cmd_strike)
    g = sub.add_parser("guard", help="say what a rule denies")
    g.add_argument("id")
    g.add_argument("--paths", nargs="+")
    g.add_argument("--commands", nargs="+")
    g.add_argument("--watch", action="store_true", help="remind on the first break, deny from the second")
    g.set_defaults(fn=cmd_guard)
    al = sub.add_parser("allow", help="open a block for one action; only the person can approve this")
    al.add_argument("id")
    al.add_argument("--once", action="store_true", help="(always for one action; kept for readability)")
    al.set_defaults(fn=cmd_allow)
    le = sub.add_parser("learn", help="record a command that fails here and the one that works")
    le.add_argument("--tried", required=True)
    le.add_argument("--works", required=True)
    le.add_argument("--error", default="")
    le.add_argument("--why", default="")
    le.set_defaults(fn=cmd_learn)
    dc = sub.add_parser("decline", help="the person turned a proposed instruction-file edit down")
    dc.add_argument("id")
    dc.set_defaults(fn=cmd_decline)
    sub.add_parser("lint", help="duplicates, clashes and length in the instruction files").set_defaults(fn=cmd_lint)
    sub.add_parser("review", help="everything that needs a decision").set_defaults(fn=cmd_review)
    sub.add_parser("skip", help="the last message held nothing to record").set_defaults(fn=cmd_skip)
    sub.add_parser("doctor", help="check the plugin's setup in this project").set_defaults(fn=cmd_doctor)
    h = sub.add_parser("hook", help="internal: run one hook event")
    h.add_argument("event")
    h.set_defaults(fn=None)
    return p, sub


def main(argv):
    parser, _ = build_parser()
    a = parser.parse_args(argv)
    if a.command == "hook":
        return hooks.run(a.event)
    if not a.command:
        parser.print_help()
        return 1
    root = store.find_root()
    try:
        return a.fn(a, root)
    except Exception as ex:
        store.log(root, "once %s failed: %s: %s" % (a.command, type(ex).__name__, ex))
        return fail("%s failed and nothing was written (%s)" % (a.command, type(ex).__name__))
