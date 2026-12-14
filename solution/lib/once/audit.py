"""Stale references: paths, package scripts and make targets that instruction files name and that are gone."""
import json
import os
import re

from . import store

SPAN = re.compile(r"`([^`\n]+)`")
STRIP = ".,;:()[]\"'!?"


def _looks_like_a_path(token, backticked):
    if not token or "://" in token or token[0] in "@~$<-#" or re.search(r"[*?{}|=\\]", token):
        return False
    if "/" in token.strip("/"):
        return bool(re.search(r"[A-Za-z0-9]", token))
    return backticked and bool(re.fullmatch(r"[\w.\-]+\.[A-Za-z]\w{0,5}", token))  # `build.sh`


def references(line):
    """(kind, name) pairs a line refers to: ("path", "scripts/build.sh"), ("script", "lint"), ("make", "dist")."""
    out = []
    spans = SPAN.findall(line)
    for span in spans:
        m = re.match(r"\s*(?:npm|pnpm|yarn|bun)\s+run\s+([\w:.\-]+)", span)
        if m:
            out.append(("script", m.group(1)))
        m = re.match(r"\s*make\s+([\w.\-]+)\s*$", span)
        if m:
            out.append(("make", m.group(1)))
        for token in span.split():
            if _looks_like_a_path(token.strip(STRIP), True):
                out.append(("path", token.strip(STRIP)))
    for token in SPAN.sub(" ", line).split():
        token = token.strip(STRIP + "*_")
        if _looks_like_a_path(token, False):
            out.append(("path", token))
    return out


class Project:
    """What exists in the project now, and what git remembers. Read once per audit."""

    def __init__(self, root):
        self.root = root
        self.is_git = bool(store.git(root, "rev-parse", "--git-dir"))
        self._renames = None
        self._files = None
        try:
            with open(os.path.join(root, "package.json")) as f:
                self.scripts = set((json.load(f).get("scripts") or {}).keys())
        except Exception:
            self.scripts = None
        try:
            with open(os.path.join(root, "Makefile")) as f:
                self.targets = set(re.findall(r"(?m)^([\w.\-]+)\s*:", f.read()))
        except OSError:
            self.targets = None

    def renames(self):
        if self._renames is None:
            self._renames, sha = [], ""
            log = store.git(self.root, "log", "-M", "--diff-filter=R", "--name-status", "--format=%h", "-n", "300")
            for line in log.splitlines():
                parts = line.split("\t")
                if len(parts) == 3 and parts[0].startswith("R"):
                    self._renames.append((parts[1], parts[2], sha))
                elif line.strip():
                    sha = line.strip()
        return self._renames

    def files(self):
        if self._files is None:
            listed = store.git(self.root, "ls-files", "-co", "--exclude-standard") if self.is_git else ""
            self._files = listed.splitlines()[:20000]
            if not self._files:
                for folder, dirs, names in os.walk(self.root):
                    dirs[:] = [d for d in dirs if not d.startswith(".") and d != "node_modules"]
                    self._files += [os.path.relpath(os.path.join(folder, n), self.root) for n in names]
                    if len(self._files) > 20000:
                        break
        return self._files

    def where_it_went(self, path):
        """(new path, how we know) for a path that is gone, or (None, None)."""
        for old, new, sha in self.renames():
            if old == path and os.path.exists(os.path.join(self.root, new)):
                return new, "renamed in %s" % sha
            if old.startswith(path + "/") and new.endswith(old[len(path):]):
                moved = new[:len(new) - len(old[len(path):])]
                if moved and os.path.exists(os.path.join(self.root, moved)):
                    return moved, "moved in %s" % sha
        same_name = [f for f in self.files() if os.path.basename(f) == os.path.basename(path)
                     and os.path.exists(os.path.join(self.root, f))]  # git still lists a file deleted but not committed
        if len(same_name) == 1:
            return same_name[0], "a file of that name is there now"
        return None, None

    def was_here(self, path):
        if self.is_git and store.git(self.root, "log", "--oneline", "-1", "--", path):
            return True
        return os.path.isdir(os.path.join(self.root, path.split("/")[0])) and "/" in path


def stale(root):
    """Every stale reference in the instruction files: dicts with file, line, ref, problem and fix."""
    project, out = Project(root), []
    for rel in store.instruction_files(root):
        try:
            with open(os.path.join(root, rel)) as f:
                lines = f.read().splitlines()[:600]
        except OSError:
            continue
        for number, line in enumerate(lines, 1):
            for kind, name in references(line):
                problem = fix = None
                if kind == "path":
                    path = name.rstrip("/")
                    while path.startswith("./"):
                        path = path[2:]
                    if path.startswith("/") or os.path.exists(os.path.join(root, path)):
                        continue
                    new, how = project.where_it_went(path)
                    if not new and not project.was_here(path):
                        continue  # never a path of this project: leave it alone
                    problem = "names `%s`, which is gone" % name
                    fix = "it is `%s` now (%s)" % (new, how) if new else "nothing took its place; the line may need to go"
                elif kind == "script" and project.scripts is not None and name not in project.scripts:
                    problem = "names the package script `%s`, which package.json does not have" % name
                    fix = "scripts there: %s" % (", ".join(sorted(project.scripts)[:8]) or "none")
                elif kind == "make" and project.targets is not None and name not in project.targets:
                    problem = "names the make target `%s`, which the Makefile does not have" % name
                    fix = "targets there: %s" % (", ".join(sorted(project.targets)[:8]) or "none")
                if problem:
                    out.append({"file": rel, "line": number, "ref": name, "problem": problem, "fix": fix})
            if len(out) >= 20:
                return out
    return out


def describe(item):
    return "%s line %d %s; %s." % (item["file"], item["line"], item["problem"], item["fix"])
