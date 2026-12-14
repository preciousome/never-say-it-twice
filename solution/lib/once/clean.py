"""Keeping the instructions clean: one line per rule, replaced in place, no duplicates, no contradictions.

The gate matches on the subject of a sentence (the same path, command, tool or package), not on its wording:
"we moved to pnpm" and "use npm" share no words, but both are about the package manager. A script can see that two
sentences share a subject; only Claude can tell whether one replaces the other. So the gate stops and asks.
"""
import os
import re

from . import match, store
from .scrub import scrub

# Tools of one kind are one subject. Saying something about one of them may contradict a line about another.
KINDS = {
    "the JavaScript package manager": "npm pnpm yarn bun",
    "the Python package manager": "pip poetry uv pipenv conda",
    "the JavaScript test runner": "jest vitest mocha jasmine ava playwright cypress",
    "the Python test runner": "pytest unittest nose tox",
    "the data store": "postgres postgresql mysql mariadb sqlite mongodb mongo redis dynamodb kafka rabbitmq",
    "the linter or formatter": "eslint prettier biome ruff black flake8 pylint rubocop gofmt",
    "the bundler": "webpack vite rollup esbuild parcel turbopack",
    "the export style": "named-exports default-exports",
    "indentation": "tabs spaces",
    "the quote style": "single-quotes double-quotes",
    "the default branch": "main master trunk",
    "how history is rewritten": "force-push force-pushing rebase squash amend",
}
TOOL_KIND = {tool: kind for kind, tools in KINDS.items() for tool in tools.split()}


def subjects_text(text):
    """A sentence in lower case with two-word tool names joined, so that they can be looked up."""
    low = " " + (text or "").lower() + " "
    low = re.sub(r"\b(named|default)\s+exports?\b", r"\1-exports", low)
    low = re.sub(r"\b(single|double)\s+quotes?\b", r"\1-quotes", low)
    return re.sub(r"\bforce[\s-]push(ing|es|ed)?\b", "force-push", low)


def subjects(text, scope=None):
    """What a sentence is about: {subject: how to show it}."""
    out, low = {}, subjects_text(text)
    for word in re.findall(r"[a-z][a-z0-9\-]+", low):
        if word in TOOL_KIND:
            out["kind:" + TOOL_KIND[word]] = TOOL_KIND[word]
    for span in re.findall(r"`([^`\n]+)`", text or ""):
        first = span.strip().split()
        if first and "/" not in first[0] and len(span.split()) > 1:
            out["command:" + " ".join(span.lower().split())] = "the command `%s`" % span.strip()
    tokens = re.findall(r"`([^`\s]+)`", text or "") + (text or "").replace("`", " ").split()
    for token in tokens:
        token = token.strip(".,;:()[]\"'!?*")
        if "/" in token.strip("/") and "://" not in token and not token.startswith(("@", "-")):
            prefix = match.glob_prefix(token)
            if prefix and re.search(r"[A-Za-z]", prefix) and (os.sep in prefix or token.endswith("/") or "*" in token
                                                               or "." in os.path.basename(prefix)):
                out["path:" + prefix.lower()] = "`%s`" % prefix
        elif token.endswith("/") and re.fullmatch(r"[\w.\-]+/", token):
            out["path:" + token.rstrip("/").lower()] = "`%s`" % token
    for glob in (scope or {}).get("paths") or []:
        if match.glob_prefix(glob):
            out["path:" + match.glob_prefix(glob).lower()] = "`%s`" % match.glob_prefix(glob)
    for pattern in (scope or {}).get("commands") or []:
        out["command:" + pattern.lower()] = "the command `%s`" % pattern
    return out


def tools_named(text):
    low = subjects_text(text)
    return {w for w in re.findall(r"[a-z][a-z0-9\-]+", low) if w in TOOL_KIND}


def same_words(a, b):
    """Do two sentences say much the same in different words?"""
    ka, kb = match.keywords(a), match.keywords(b)
    shared = ka & kb
    return len(shared) >= 2 and len(shared) / max(1, min(len(ka), len(kb))) >= 0.6


def rule_lines(root):
    """Lines of the instruction files that state something: (file, line number, text)."""
    out = []
    for rel in store.instruction_files(root):
        try:
            with open(os.path.join(root, rel)) as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        fenced = False
        for number, line in enumerate(lines, 1):
            s = line.strip()
            if s.startswith("```"):
                fenced = not fenced
            if fenced or not s or s.startswith(("#", "```", "---", "<!--", "<", "|", "paths:")) or len(s) < 8:
                continue
            out.append((rel, number, s))
    return out


def clashes(root, text, scope=None, skip_ids=()):
    """Things already written that share a subject with this sentence: (label, shown text, subject)."""
    mine, out = subjects(text, scope), []
    for e in store.load_entries(root):
        if e["id"] in skip_ids or e.get("kind") == "lesson":
            continue
        theirs = subjects(e.get("text", ""), e.get("scope"))
        shared = sorted(set(mine) & set(theirs))
        if shared or same_words(text, e.get("text", "")):
            out.append((e["id"], "%s (%s)" % (e.get("text", ""), store.by_line(e)), mine[shared[0]] if shared else "the same words"))
    homes = {(e.get("home") or {}).get("text") for e in store.load_entries(root)}
    for rel, number, line in rule_lines(root):
        if line in homes:
            continue  # this line is the home of an entry listed above
        shared = sorted(set(mine) & set(subjects(line)))
        if shared or same_words(text, line):
            out.append(("%s:%d" % (rel, number), line, mine[shared[0]] if shared else "the same words"))
    return out[:6]


def line_at(root, where):
    """The text of "CLAUDE.md:3", or None."""
    rel, _, number = where.rpartition(":")
    try:
        with open(os.path.join(root, rel)) as f:
            return f.read().splitlines()[int(number) - 1]
    except (OSError, ValueError, IndexError):
        return None


def _norm(s):
    return " ".join(re.sub(r"^[\-*\d.\s]+", "", s.strip()).lower().split()).rstrip(".")


def sync(root):
    """Bring each entry's record of its instruction-file line in step with the files. Returns what it noticed."""
    notes, texts = [], {}
    for rel in store.instruction_files(root):
        try:
            with open(os.path.join(root, rel)) as f:
                texts[rel] = [_norm(line) for line in f.read().splitlines()]
        except OSError:
            pass
    everywhere = [line for lines in texts.values() for line in lines]
    for e in store.load_entries(root):
        home = e.get("home") or {}
        state, new, old = home.get("state"), _norm(home.get("text") or ""), _norm(home.get("old") or "")
        if state == "pending" and new and new in everywhere:
            home["state"] = "applied"
            store.save_entry(root, e)
            if old and old != new and old in everywhere:
                notes.append("the old line \"%s\" is still there next to its replacement; remove it." % home["old"].strip())
        elif state == "applied" and new and new not in everywhere and e.get("source") != "adopted":
            store.end_entry(root, e, "its line was removed from %s" % (home.get("file") or "the instruction file"))
    return notes


def lint(root):
    """Problems in the instruction files: duplicates, lines on one subject, length, secrets."""
    out, lines = [], rule_lines(root)
    for i, (rel_a, n_a, a) in enumerate(lines):
        for rel_b, n_b, b in lines[i + 1:]:
            kinds = sorted(k for k in set(subjects(a)) & set(subjects(b)) if k.startswith("kind:"))
            if kinds and tools_named(a) != tools_named(b):
                out.append("%s:%d and %s:%d are both about %s and name different ones; keep the one that is true now."
                           % (rel_a, n_a, rel_b, n_b, kinds[0][5:]))
            elif _norm(a) == _norm(b) or same_words(a, b):
                out.append("%s:%d and %s:%d say the same thing; keep one." % (rel_a, n_a, rel_b, n_b))
        if len(out) >= 8:
            break
    for rel in store.instruction_files(root):
        try:
            with open(os.path.join(root, rel)) as f:
                text = f.read()
        except OSError:
            continue
        count = len(text.splitlines())
        if count > 200:
            out.append("%s is %d lines; over 200 it is followed less well. Move folder rules out with "
                       "`once remember --paths`, and drop what no longer matters." % (rel, count))
        for number, line in enumerate(text.splitlines(), 1):
            if scrub(line, root)[1]:
                out.append("%s:%d looks like it holds a secret; replace the value with its name now." % (rel, number))
    return out


def proposal(e):
    """The exact instruction-file edit for an entry whose home is pending, as text for Claude."""
    home = e.get("home") or {}
    if home.get("state") != "pending":
        return ""
    if home.get("old") and home.get("text"):
        return ("Proposed edit, to make with the Edit tool so the person sees it: in %s, replace the line\n    %s\n"
                "with\n    %s\nReplace it in place; do not add a second line. If the person turns it down: once decline %s"
                % (home["file"], home["old"].strip(), home["text"], e["id"]))
    if home.get("old"):
        return ("Proposed edit, to make with the Edit tool so the person sees it: in %s, remove the line\n    %s\n"
                "It is replaced by a rule that is temporary or applies to one place, which Once brings up itself. "
                "If the person turns it down: once decline %s" % (home["file"], home["old"].strip(), e["id"]))
    return ("Proposed edit, to make with the Edit tool so the person sees it: add this one line to %s, next to the "
            "other rules%s:\n    %s\nIf the person turns it down: once decline %s"
            % (home["file"], " (create the file if it is not there)" if home.get("create") else "", home["text"], e["id"]))
