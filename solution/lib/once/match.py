"""Matching by words: which entries a prompt is about."""
import re

STOP = set("""a an and are as at be been but by can could did do does for from had has have how i if in into is it its
me my no not of on or our should so than that the their them then there these they this to too us use used using was we
were what when where which who why will with would you your about after all also any because before just make more need
now only out over please some such up via want yes let lets file files code project change changes add new""".split())


def words(text):
    """Lower-case words of a text, with endings folded: "Merging branches" -> ["merg", "branch"]."""
    out = []
    for w in re.findall(r"[a-z0-9]+", (text or "").lower()):
        for end in ("ing", "ed", "es", "s"):
            if len(w) > len(end) + 3 and w.endswith(end):
                w = w[:-len(end)]
                break
        if len(w) > 4 and w.endswith("e"):
            w = w[:-1]  # so that release, releases, released and releasing are one word
        out.append(w)
    return out


def keywords(text):
    return {w for w in words(text) if len(w) >= 3 and w not in STOP}


def about(prompt_keys, entry):
    """How strongly a prompt is about an entry: the number of key words they share, 0 if too few."""
    keys = keywords(entry.get("text", "") + " " + entry.get("why", ""))
    shared = prompt_keys & keys
    if len(shared) >= 2 or any(len(w) >= 6 for w in shared):
        return len(shared)
    return 0


# ---- matching by place: which entries a tool call falls under ----

import os
import shlex

CHANGES_FILES = re.compile(
    r"\b(?:rm|mv|cp|tee|truncate|patch|touch|mkdir|rmdir|chmod|chown|ln|dd)\b|\bsed\s+-\w*i|\bperl\s+-\w*i"
    r"|\bgit\s+(?:rm|mv|restore|checkout|apply|clean|stash)\b|>")


def scope_of(e):
    s = e.get("scope") or {}
    return {k: list(s.get(k) or []) for k in ("paths", "commands", "topics")}


def is_scoped(e):
    return any(scope_of(e).values())


def _glob_regex(glob):
    g = glob.strip()
    while g.startswith("./"):
        g = g[2:]
    if g.endswith("/"):
        g += "**"
    out, i = "", 0
    while i < len(g):
        if g.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif g.startswith("**", i):
            out, i = out + ".*", i + 2
        elif g[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif g[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(g[i]), i + 1
    return out


def glob_prefix(glob):
    """The part of a glob before its first wildcard, without a trailing slash: "src/checkout/**" -> "src/checkout"."""
    g = glob.strip()
    while g.startswith("./"):
        g = g[2:]
    return re.split(r"[*?]", g, 1)[0].rstrip("/")


def path_match(globs, rel):
    """Does a path (relative to the project) fall under any of these globs? A plain folder name covers what is in it."""
    for glob in globs:
        rx = _glob_regex(glob)
        if re.fullmatch(rx, rel):
            return True
        if not re.search(r"[*?]", glob) and re.fullmatch(rx.rstrip("/") + "/.*", rel):
            return True
        if "/" not in glob.strip("/") and re.search(r"[*?]", glob) and re.fullmatch(rx, os.path.basename(rel)):
            return True
    return False


def bash_paths(root, cwd, command):
    """Paths inside the project that a Bash command names, relative to the project."""
    try:
        parts = shlex.split(command)
    except ValueError:
        parts = command.split()
    out, base = [], os.path.realpath(root)
    for part in parts:
        for piece in re.split(r"[=<>;&|()]+", part):
            if not piece or piece.startswith("-"):
                continue
            full = os.path.normpath(piece if os.path.isabs(piece) else os.path.join(cwd or root, piece))
            parent = os.path.realpath(os.path.dirname(full))
            full = os.path.join(parent, os.path.basename(full))
            if full.startswith(base + os.sep):
                out.append(os.path.relpath(full, base).replace(os.sep, "/"))
    return out


def bash_touches(root, cwd, command, globs):
    """Does a Bash command name a path under these globs, or the folder they are in?"""
    prefixes = [glob_prefix(g) for g in globs]
    for rel in bash_paths(root, cwd, command):
        if path_match(globs, rel):
            return True
        if any(p and (rel == p or p.startswith(rel + "/")) for p in prefixes):
            return True
    return False


def command_match(patterns, command):
    for pattern in patterns:
        try:
            if re.search(pattern, command):
                return True
        except re.error:
            if pattern in command:
                return True
    return False


def changes_files(call):
    """Is this tool call one that changes files (an edit, or a Bash command with a changing verb)?"""
    if call["tool"] == "Bash":
        return bool(CHANGES_FILES.search(call["command"]))
    return call["tool"] in ("Edit", "Write", "NotebookEdit")


def in_scope(e, call, root):
    """Returns "path", "command" or None: how a tool call falls under an entry's scope."""
    s = scope_of(e)
    if call["tool"] == "Bash":
        if s["commands"] and command_match(s["commands"], call["command"]):
            return "command"
        if s["paths"] and bash_touches(root, call["cwd"], call["command"], s["paths"]):
            return "path"
    elif call["rel"] and s["paths"] and path_match(s["paths"], call["rel"]):
        return "path"
    return None


def named_in(e, prompt):
    """Does a prompt name an entry's topic, or one of its paths?"""
    s = scope_of(e)
    prompt_words, low = set(words(prompt)), prompt.lower()
    if any(set(words(t)) and set(words(t)) <= prompt_words for t in s["topics"]):
        return True
    for glob in s["paths"]:
        prefix = glob_prefix(glob).lower()
        if prefix and (prefix in low or (len(os.path.basename(prefix)) >= 4 and
                                         re.search(r"\b%s\b" % re.escape(os.path.basename(prefix)), low))):
            return True
    return False
