"""Guards: a rule that is enforced by denying the tool call, not by asking again.

  block   the call is denied. The person stated a precise prohibition, or the rule was broken before.
  watch   a prohibition that has not been broken yet. The first break goes through with a reminder and is
          counted; from then on the entry is a block, so the next attempt is denied.
Prohibitions already written in an instruction file get a watch guard at session start, with no command.
A read is never blocked.

Only the person lifts a block. `once retire`, `once guard` and `once allow` on a blocked entry are refused unless
the person's last message itself names that command and that id (the UserPromptSubmit hook records it word for
word). This does not lean on the permission prompt, so it holds when permissions are bypassed.
"""
import hashlib
import os
import re
import time

from . import clean, match, store

PROHIBITS = re.compile(r"(?i)\b(?:never|do not|don't|dont|must not|mustn't|may not|no one (?:should|may)|hands off"
                       r"|off[- ]limits|not allowed|forbidden|leave\b.*\balone)\b")
CHANGING = re.compile(r"(?i)\b(?:edit|modif\w*|chang\w*|touch\w*|writ\w*|updat\w*|alter\w*|delet\w*|remov\w*|rewrit\w*"
                      r"|commit\w*|add\w*|hands off|off[- ]limits|alone)\b")
RUNNING = re.compile(r"(?i)\b(?:run|use|execute|call|invoke|type)\b")
KNOWN_COMMANDS = [
    (r"(?i)\bforce[- ]?push", r"git\s+push\b.*(?:--force\b|--force-with-lease\b|\s-f\b)"),
    (r"(?i)--no-verify|skip (?:the )?(?:pre-?commit )?hooks", r"--no-verify\b"),
    (r"(?i)\bpush(?:ing|es)?\s+(?:directly\s+)?to\s+(?:the\s+)?(main|master)\b", r"git\s+push\b.*\b(?:main|master)\b"),
    (r"(?i)\b(?:amend\w*)\b", r"git\s+commit\b.*--amend\b"),
    (r"(?i)\brebas\w+", r"git\s+rebase\b"),
]


def guardable(e):
    s = match.scope_of(e)
    return bool(s["paths"] or s["commands"])


def guard_scope_of(line, root):
    """The paths and commands a written prohibition is about, or None when a script cannot tell."""
    if not PROHIBITS.search(line):
        return None
    paths, commands = [], []
    spans = re.findall(r"`([^`\n]+)`", line)
    tokens = [t.strip(".,;:()[]\"'!?") for t in line.replace("`", " ").split()]
    if CHANGING.search(line):
        for token in tokens:
            bare = token.rstrip("/")
            if not bare or not re.search(r"[A-Za-z]", bare) or "://" in token or re.search(r"[*?=|<>$]", token):
                continue
            full = os.path.join(root, bare)
            if (token.endswith("/") or "/" in bare) and os.path.isdir(full):
                paths.append(bare + "/**")
            elif "/" in bare and os.path.isfile(full):
                paths.append(bare)
            elif token.endswith("/") and re.fullmatch(r"[\w.\-/]+", bare):
                paths.append(bare + "/**")  # a folder that is not there yet is still off limits
    for hint, pattern in KNOWN_COMMANDS:
        if re.search(hint, line):
            commands.append(pattern)
    if RUNNING.search(line) and not commands:
        for span in spans:
            words = span.strip().split()
            if words and "/" not in words[0] and re.fullmatch(r"[\w.\-]+", words[0]) and not os.path.exists(os.path.join(root, span.strip())):
                commands.append(r"(?:^|[;&|(]\s*)" + r"\s+".join(re.escape(w) for w in words) + r"(?:\s|$)")
                break  # the first command named is the one forbidden; a later one is usually what to use instead
    if not paths and not commands:
        return None
    return {"paths": sorted(set(paths)), "commands": commands, "topics": []}


def adopt(root):
    """Give every prohibition written in an instruction file a watch guard. Returns the entries in force."""
    lines = clean.rule_lines(root)
    written = {line for _, _, line in lines}
    for e in store.load_entries(root):
        if e.get("source") == "adopted" and (e.get("home") or {}).get("text") not in written:
            store.end_entry(root, e, "its line was removed from %s" % (e.get("home") or {}).get("file"))
            e["announced"] = True
            store.save_entry(root, e)
    for rel, _, line in lines:
        scope = guard_scope_of(line, root)
        if not scope:
            continue
        ident = "w" + hashlib.sha1(" ".join(line.lower().split()).encode()).hexdigest()[:5]
        if store.find_entry(root, ident):
            continue  # already adopted, or retired by the person: not adopted again
        store.save_entry(root, {
            "id": ident, "kind": "rule", "status": "active", "who": "written in %s" % rel, "when": store.today(),
            "scope": scope, "mode": "watch", "strikes": 0, "source": "adopted",
            "home": {"file": rel, "text": line, "state": "applied"},
            "text": re.sub(r"^[\-*\d.\s]+", "", line), "why": ""})


def hits(e, call, root):
    """Does this tool call do what the entry forbids? A read never does."""
    how = match.in_scope(e, call, root)
    return how == "command" or (how == "path" and match.changes_files(call))


def check(call, root, live):
    """Returns ("deny", entry), ("warn", entry) or (None, None) for a tool call."""
    shared = None
    for e in live:
        if e.get("mode") not in ("block", "watch") or not hits(e, call, root):
            continue
        shared = shared if shared is not None else store.load_shared(root)
        if e["id"] in (shared.get("allowed") or {}):
            del shared["allowed"][e["id"]]  # one action, then closed again
            store.save_shared(root, shared)
            continue
        if e["mode"] == "watch":
            e["strikes"], e["mode"] = int(e.get("strikes") or 0) + 1, "block"
            store.save_entry(root, e)
            return "warn", e
        shared.setdefault("denied", {})[e["id"]] = time.time()
        store.save_shared(root, shared)
        return "deny", e
    return None, None


LIFTS = ("retire", "guard", "allow")
SAID = re.compile(r"\bonce\s+(retire|guard|allow)\s+\[?([A-Za-z0-9]+)")
LIFT_WORDS = re.compile(r"\b(?:retire|guard|allow)\b|--replaces")


def note_said(shared, prompt):
    """Keep the lift commands the person typed in this message. The next message replaces them."""
    shared["said"] = [[command, ident] for command, ident in SAID.findall(prompt or "")][:20]


def by_claude():
    """Claude Code marks every shell it starts. The person's own terminal does not carry the mark."""
    return bool(os.environ.get("CLAUDECODE"))


def typed(command, e):
    return "once allow %s --once" % e["id"] if command == "allow" else "once %s %s" % (command, e["id"])


def refusal(command, e):
    return ("[%s] is blocked, and only the person can lift this: they type `%s` in their own message. Tell them "
            "what was denied and why, and stop there. It is not run for them unless their last message names that "
            "command and that id." % (e["id"], typed(command, e)))


def lift_refused(root, command, e):
    """None when this lift may go ahead, else why not. Entries that are not blocked are never refused."""
    if not e or e.get("status") != "active" or e.get("mode") != "block":
        return None
    if [command, e["id"]] in (store.load_shared(root).get("said") or []):
        return None
    return refusal(command, e)


def lift_used(root, command, e):
    """The person's word covers one run of the command they typed."""
    shared = store.load_shared(root)
    if [command, e["id"]] in (shared.get("said") or []):
        shared["said"].remove([command, e["id"]])
        store.save_shared(root, shared)


def lift_in(command, args, root):
    """(what kind of lift, the blocked entry) for a Bash command, or (None, None).

    args is the argument list when the command is exactly one plain `once` call, else None."""
    blocked = [e for e in store.load_entries(root) if e.get("mode") == "block"]
    if not blocked:
        return None, None
    if args is not None:
        kind = args[0] if args and args[0] in LIFTS else "retire" if any(a.startswith("--replaces") for a in args) else None
        words = {w for a in args[1:] for w in a.split("=")}
        for e in blocked if kind else []:
            if e["id"] in words:
                return kind, e
        return None, None
    # Anything else that names `once` and a lift: chained, piped, wrapped, or with the id worked out by the shell.
    if not (re.search(r"\bonce\b", command) and LIFT_WORDS.search(command)):
        return None, None
    words = set(re.findall(r"[A-Za-z0-9]+", command))
    for e in blocked:
        if e["id"] in words:
            return "wrapped", e
    if "CLAUDECODE" in command or re.search(r"[$`]", command):
        return "wrapped", blocked[0]
    return None, None


def allow_once(root, e):
    """Open a block for one action."""
    shared = store.load_shared(root)
    if not (shared.get("denied") or {}).get(e["id"]):
        return "nothing has been denied under [%s]; there is nothing to open" % e["id"]
    shared.setdefault("allowed", {})[e["id"]] = time.time()
    store.save_shared(root, shared)
    return None
