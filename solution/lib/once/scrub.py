"""The one secret scrubber. Every byte Once writes goes through scrub() first (see store.py).

It removes four kinds of thing and puts "[secret removed]" in their place:
  1. known token shapes (provider keys, GitHub and npm tokens, cloud key ids, JWTs, private keys, bearer tokens,
     passwords inside URLs);
  2. the value in an assignment to a secret-looking name (password=..., api_key: ..., "the token is ...");
  3. the project's own secrets: every value in its .env files and in secret-named environment variables.
     They are read into memory, compared, and never stored, logged or printed;
  4. long random-looking strings.
"""
import math
import os
import re
import subprocess

MARK = "[secret removed]"

TOKEN_SHAPES = [re.compile(p) for p in (
    r"sk-(?:ant-)?[A-Za-z0-9_\-]{20,}",
    r"(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}",
    r"github_pat_[A-Za-z0-9_]{30,}",
    r"npm_[A-Za-z0-9]{30,}",
    r"(?:AKIA|ASIA)[0-9A-Z]{16}",
    r"xox[abprs]-[A-Za-z0-9\-]{10,}",
    r"AIza[0-9A-Za-z_\-]{30,}",
    r"(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{16,}",
    r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}",
    r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----[\s\S]*?(?:-----END (?:[A-Z]+ )*PRIVATE KEY-----|\Z)",
    r"(?i)\bbearer\s+[A-Za-z0-9._~+/\-]{16,}=*",
)]
URL_PASSWORD = re.compile(r"\b([a-z][a-z0-9+.\-]*://)[^/\s:@]+:[^/\s@]+@")
SECRET_NAME = r"(?:passw(?:or)?d|passwd|pwd|secret|token|api[_\- ]?key|access[_\- ]?key|private[_\- ]?key|credentials?|dsn|auth(?:orization)?(?![a-z]))"
ASSIGNMENT = re.compile(
    r"(?i)\b([A-Za-z0-9_.\-]*" + SECRET_NAME + r"[A-Za-z0-9_\-]*)(\s*[:=]\s*|\s+is\s+)(\"[^\"\n]*\"|'[^'\n]*'|[^\s\"',;)]+)")
RANDOM_LOOKING = re.compile(r"[A-Za-z0-9+_=\-]{24,}")
HEX = re.compile(r"\b[0-9a-f]{32,}\b")
NOT_A_VALUE = ("$", "<", "{", "[", "process.", "os.", "env.", "env(", "getenv", "none", "null", "true", "false",
               "required", "missing", "unset", "not", "never", "kept", "stored", "that", "the", "in", "a")
ORDINARY = {"localhost", "development", "production", "staging", "test", "testing", "true", "false", "none", "null",
            "debug", "info", "warn", "error", "yes", "no", "on", "off", "example", "changeme", "default", "local"}


def _entropy(s):
    counts = {}
    for c in s:
        counts[c] = counts.get(c, 0) + 1
    return -sum(n / len(s) * math.log2(n / len(s)) for n in counts.values())


def _looks_random(s):
    digits = sum(c.isdigit() for c in s)
    return (digits >= 3 and any(c.islower() for c in s) and any(c.isupper() for c in s) and _entropy(s) >= 4.0)


def _is_git_object(root, s):
    if not root or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", s):
        return False
    try:
        return subprocess.run(["git", "-C", root, "cat-file", "-e", s], capture_output=True, timeout=2).returncode == 0
    except Exception:
        return False


def _env_value_is_secret(name, value):
    v = value.strip()
    if len(v) < 4 or v.lower() in ORDINARY or re.fullmatch(r"[\d.,:\-]+", v):
        return False
    if re.search(SECRET_NAME, name, re.I) or re.search(r"(?i)(^|_)key($|_)", name):
        return True
    if re.fullmatch(r"[a-z0-9.\-]+\.[a-z]{2,}(:\d+)?", v) or v.startswith(("/", "./", "~")):
        return False  # a plain host name or a path
    if " " in v:
        return False
    has_letter, has_digit = any(c.isalpha() for c in v), any(c.isdigit() for c in v)
    return (len(v) >= 8 and has_letter and has_digit) or len(v) >= 20


_cache = {}


def project_secrets(root):
    """The secret values of this project, longest first. Held in memory only."""
    if root in _cache:
        return _cache[root]
    values = set()
    files = []
    if root and os.path.isdir(root):
        try:
            for name in sorted(os.listdir(root)):
                path = os.path.join(root, name)
                if name.startswith(".env") and os.path.isfile(path):
                    files.append(path)
                elif os.path.isdir(path) and not name.startswith(".") and name != "node_modules" and len(files) < 40:
                    try:
                        files += [os.path.join(path, n) for n in os.listdir(path) if n.startswith(".env")]
                    except OSError:
                        pass
        except OSError:
            pass
    for path in files[:40]:
        if re.search(r"\.(example|sample|template)$", path):
            continue
        try:
            with open(path, errors="replace") as f:
                lines = f.read(200000).splitlines()
        except OSError:
            continue
        for line in lines:
            m = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_.\-]*)\s*=\s*(.*)$", line)
            if not m:
                continue
            name, value = m.group(1), m.group(2).strip()
            if value[:1] in "\"'" and value.endswith(value[:1]) and len(value) >= 2:
                value = value[1:-1]
            else:
                value = value.split(" #")[0].strip()
            if _env_value_is_secret(name, value):
                values.add(value)
            m = URL_PASSWORD.search(value)
            if m:
                password = value[m.end(1):m.end() - 1].split(":", 1)[-1]
                if len(password) >= 4:
                    values.add(password)
    for name, value in os.environ.items():
        if re.search(SECRET_NAME, name, re.I) and len(value) >= 8 and " " not in value:
            values.add(value)
    _cache[root] = sorted(values, key=len, reverse=True)
    return _cache[root]


def scrub(text, root=None):
    """Return (clean_text, found). found is True when something was removed."""
    if not isinstance(text, str) or not text:
        return text, False
    out = text
    for value in project_secrets(root):
        out = out.replace(value, MARK)
    for shape in TOKEN_SHAPES:
        out = shape.sub(MARK, out)
    out = URL_PASSWORD.sub(lambda m: m.group(1) + MARK + "@", out)

    def assignment(m):
        value = m.group(3).strip("\"'")
        if len(value) < 6 or value.lower().startswith(NOT_A_VALUE) or MARK in value:
            return m.group(0)
        return m.group(1) + m.group(2) + MARK

    out = ASSIGNMENT.sub(assignment, out)
    out = HEX.sub(lambda m: m.group(0) if _is_git_object(root, m.group(0)) else MARK, out)
    out = RANDOM_LOOKING.sub(lambda m: MARK if _looks_random(m.group(0)) else m.group(0), out)
    return out, out != text


def scrub_all(value, root=None):
    """scrub() for every string inside a dict or list. Returns (clean_value, found)."""
    if isinstance(value, str):
        return scrub(value, root)
    if isinstance(value, list):
        pairs = [scrub_all(v, root) for v in value]
        return [p[0] for p in pairs], any(p[1] for p in pairs)
    if isinstance(value, dict):
        pairs = {k: scrub_all(v, root) for k, v in value.items()}
        return {k: p[0] for k, p in pairs.items()}, any(p[1] for p in pairs.values())
    return value, False
