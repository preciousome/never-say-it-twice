"""The `once` command line. Every command prints short plain text for Claude to read."""
import argparse
import os
import sys
import time

from . import hooks, match, store


def fail(message):
    sys.stderr.write("once: %s\n" % message)
    return 1


def show(e):
    lines = ["[%s] %s" % (e["id"], e.get("text", ""))]
    lines.append("    %s, %s; decided by %s on %s" % (e.get("kind"), e.get("status"), e.get("who") or "unknown",
                                                    e.get("when")))
    if e.get("why"):
        lines.append("    why: " + e["why"])
    if match.is_scoped(e):
        lines.append("    applies only to: " + "; ".join("%s %s" % (k, ", ".join(v)) for k, v in match.scope_of(e).items() if v))
    if e.get("status") == "ended":
        lines.append("    ended %s: %s" % (e.get("ended_on"), e.get("ended_because")))
    return "\n".join(lines)


def cmd_remember(a, root):
    text = " ".join(a.text.split())
    if not text:
        return fail("give the rule or decision as one sentence")
    e = {"id": store.new_id(root, text), "kind": a.kind, "status": "active",
         "who": a.who or store.git(root, "config", "user.name") or "the person in the session",
         "recorded_by": store.git(root, "config", "user.name") or None, "when": store.today(),
         "scope": {"paths": a.paths or [], "commands": a.commands or [], "topics": a.topics or []},
         "mode": "note" if a.kind == "decision" else "remind", "strikes": 0, "source": "said",
         "text": text, "why": " ".join((a.why or "").split())}
    e = store.save_entry(root, e)
    print("Recorded [%s]: %s" % (e["id"], e["text"]))
    print("  %s, by %s on %s%s" % (e["kind"], e["who"], e["when"], "; why: " + e["why"] if e["why"] else ""))
    if match.is_scoped(e):
        s = match.scope_of(e)
        print("  applies only to: " + "; ".join("%s %s" % (k, ", ".join(v)) for k, v in s.items() if v))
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
