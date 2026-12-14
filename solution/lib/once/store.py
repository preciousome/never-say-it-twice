"""Where Once keeps things, and the only functions that write.

Everything lives in the project, under .claude/once/:
  active/<id>-<slug>.md   one entry in force
  ended/<id>-<slug>.md    one entry that ended
  .state/                 per-session state and the plugin's log; ignored by git through .claude/once/.gitignore
write_text() and write_json() are the only write paths, and both scrub first. If the scrubber fails, nothing is written.
"""
import datetime
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time

from .scrub import scrub, scrub_all

STORE = os.path.join(".claude", "once")
FIELDS = ["id", "kind", "status", "who", "recorded_by", "when", "scope", "until", "mode", "strikes", "home", "source",
          "tried", "error", "works", "replaces", "ended_on", "ended_because", "announced"]


def git(root, *args, timeout=3):
    """Output of a git command in the project, or "" when it fails or there is no git."""
    try:
        r = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def git_ok(root, *args):
    try:
        return subprocess.run(["git", "-C", root] + list(args), capture_output=True, timeout=3).returncode == 0
    except Exception:
        return False


def find_root(start=None):
    """The project folder. Hooks get CLAUDE_PROJECT_DIR; the CLI does not, so it walks up from where it is."""
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env and os.path.isdir(env):
        return os.path.realpath(env)
    here = os.path.realpath(start or os.getcwd())
    home = os.path.realpath(os.path.expanduser("~"))
    p = here
    while p not in (home, os.path.dirname(p)):
        if os.path.isdir(os.path.join(p, STORE)):
            return p
        p = os.path.dirname(p)
    return git(here, "rev-parse", "--show-toplevel") or here


def today():
    """Today's date from the system clock. ONCE_TODAY overrides it, for tests only."""
    return os.environ.get("ONCE_TODAY") or datetime.date.today().isoformat()


def store_dir(root, *parts):
    return os.path.join(root, STORE, *parts)


def _atomic(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def ensure_store(root):
    ignore = store_dir(root, ".gitignore")
    if not os.path.exists(ignore):
        _atomic(ignore, ".state/\n")  # fixed text written by the plugin; only ever inside .claude/once/


def write_text(root, path, text):
    """Scrub, then write. Raises if the scrubber fails, so nothing unscrubbed is ever written."""
    clean, _ = scrub(text, root)
    ensure_store(root)
    _atomic(path, clean)


def write_json(root, path, value):
    clean, _ = scrub_all(value, root)
    ensure_store(root)
    _atomic(path, json.dumps(clean, indent=1, sort_keys=True) + "\n")


def read_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def log(root, message):
    """One line in the plugin's own log, capped at 200 lines. Never raises."""
    try:
        path = store_dir(root, ".state", "once.log")
        lines = []
        if os.path.exists(path):
            with open(path) as f:
                lines = f.read().splitlines()[-199:]
        lines.append("%s %s" % (datetime.datetime.now().isoformat(timespec="seconds"), str(message)[:300]))
        write_text(root, path, "\n".join(lines) + "\n")
    except Exception:
        pass


# ---- entries ----

def _slug(text):
    words = re.findall(r"[a-z0-9]+", text.lower())[:6]
    return "-".join(words)[:48] or "entry"


def new_id(root, text):
    seed = "%s|%s" % (text, time.time())
    while True:
        seed = hashlib.sha1(seed.encode()).hexdigest()
        ident = "".join("abcdefghjkmnpqrstuvwxyz23456789"[int(seed[i:i + 2], 16) % 31] for i in (0, 2, 4, 6))
        if not find_entry(root, ident):
            return ident


def format_entry(e):
    lines = ["---"]
    for k in FIELDS:
        if k in e and e[k] is not None:
            lines.append("%s: %s" % (k, json.dumps(e[k], ensure_ascii=False)))
    lines.append("---")
    body = e.get("text", "")
    if e.get("why"):
        body += "\n\nWhy: " + e["why"]
    return "\n".join(lines) + "\n" + body + "\n"


def parse_entry(raw):
    parts = raw.split("---\n", 2)
    if len(parts) < 3:
        return None
    e = {}
    for line in parts[1].splitlines():
        key, sep, value = line.partition(": ")
        if sep:
            try:
                e[key.strip()] = json.loads(value)
            except ValueError:
                return None
    text, _, why = parts[2].strip().partition("\n\nWhy: ")
    e["text"], e["why"] = text.strip(), why.strip()
    return e if e.get("id") else None


def load_entries(root, status="active"):
    """Entries with this status, oldest first. A file that will not parse is skipped."""
    folder = store_dir(root, status)
    out = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return out
    for name in names:
        if not name.endswith(".md"):
            continue
        try:
            with open(os.path.join(folder, name)) as f:
                e = parse_entry(f.read())
        except OSError:
            e = None
        if e:
            e["_path"] = os.path.join(folder, name)
            out.append(e)
    out.sort(key=lambda e: (e.get("when", ""), e["id"]))
    return out


def find_entry(root, ident):
    for status in ("active", "ended"):
        for e in load_entries(root, status):
            if e["id"] == ident:
                return e
    return None


def save_entry(root, e):
    """Write an entry to the folder its status names, and remove it from the other one."""
    old = e.pop("_path", None)
    clean, _ = scrub_all(e, root)
    path = store_dir(root, clean.get("status", "active"), "%s-%s.md" % (clean["id"], _slug(clean.get("text", ""))))
    write_text(root, path, format_entry(clean))
    if old and os.path.realpath(old) != os.path.realpath(path) and os.path.exists(old):
        os.remove(old)
    e.update(clean)
    e["_path"] = path
    return e


def end_entry(root, e, because):
    e["status"], e["ended_on"], e["ended_because"], e["announced"] = "ended", today(), because, False
    return save_entry(root, e)


def by_line(e):
    """Who and when, for showing next to an entry: "Sam, 2026-12-13"."""
    return ", ".join(x for x in (e.get("who"), e.get("when")) if x)


# ---- state that lasts one session, and state shared between the hooks and the CLI ----

def session_path(root, session_id):
    return store_dir(root, ".state", "session-%s.json" % re.sub(r"[^A-Za-z0-9_-]", "", str(session_id))[:64])


def load_session(root, session_id):
    s = read_json(session_path(root, session_id), {})
    for key, empty in (("shown", []), ("held", []), ("failures", [])):
        s.setdefault(key, empty)
    return s


def save_session(root, session_id, s):
    write_json(root, session_path(root, session_id), s)


def load_shared(root):
    return read_json(store_dir(root, ".state", "shared.json"), {})


def save_shared(root, s):
    write_json(root, store_dir(root, ".state", "shared.json"), s)


def prune_state(root, days=7):
    folder = store_dir(root, ".state")
    try:
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if name.startswith(("session-", "loaded-")) and time.time() - os.path.getmtime(path) > days * 86400:
                os.remove(path)
    except OSError:
        pass


# ---- instruction files ----

def _loaded_prefix(session_id):
    return "loaded-%s-" % re.sub(r"[^A-Za-z0-9_-]", "", str(session_id))[:64]


def note_loaded(root, session_id, rel):
    """Claude Code loaded this instruction file into the session. One small file per event: several arrive at once."""
    name = _loaded_prefix(session_id) + hashlib.sha1(rel.encode()).hexdigest()[:12] + ".json"
    write_json(root, store_dir(root, ".state", name), {"file": rel})


def loaded_files(root, session_id):
    out, prefix = set(), _loaded_prefix(session_id)
    try:
        names = os.listdir(store_dir(root, ".state"))
    except OSError:
        return out
    for name in names:
        if name.startswith(prefix):
            out.add(read_json(store_dir(root, ".state", name), {}).get("file"))
    return out


def startup_files(root):
    """Instruction files Claude Code loads when a session starts: all but rule files limited by `paths:`."""
    out = []
    for rel in instruction_files(root):
        try:
            with open(os.path.join(root, rel)) as f:
                head = f.read(2000)
        except OSError:
            continue
        front = head.split("\n---", 1)[0] if head.startswith("---") else ""
        if not re.search(r"(?m)^paths\s*:", front):
            out.append(rel.replace(os.sep, "/"))
    return out


def instruction_files(root):
    """The project's instruction files that exist, as paths relative to the project."""
    out = [p for p in ("CLAUDE.md", "CLAUDE.local.md", os.path.join(".claude", "CLAUDE.md"))
           if os.path.isfile(os.path.join(root, p))]
    rules = os.path.join(root, ".claude", "rules")
    for folder, _, names in os.walk(rules):
        for name in sorted(names):
            if name.endswith(".md"):
                out.append(os.path.relpath(os.path.join(folder, name), root))
    return out[:50]


def is_instruction_file(root, rel):
    rel = rel.replace(os.sep, "/")
    return os.path.basename(rel) in ("CLAUDE.md", "CLAUDE.local.md") or rel.startswith(".claude/rules/")
