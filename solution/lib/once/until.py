"""End conditions: when a rule stops applying.

A closed list, checked by script. There is no "run this command" condition, because a stored instruction must
never become stored code. A `manual` condition cannot be checked, so it is asked about instead.
"""
import os
import re

from . import store

KINDS = ("date", "merged", "tag", "exists", "gone", "manual")


def _rev(root, name):
    return store.git(root, "rev-parse", "--verify", "-q", name + "^{commit}")


def _main(root):
    for name in ("main", "master"):
        if _rev(root, name):
            return name
    return "HEAD"


def _branch(root, name):
    return _rev(root, name) or _rev(root, "origin/" + name)


def _merged(root, sha):
    return bool(sha) and store.git_ok(root, "merge-base", "--is-ancestor", sha, _main(root))


def parse(spec, root):
    """Turn "merged:redesign" into a condition. Anything that is not on the list becomes a manual condition."""
    kind, sep, value = spec.partition(":")
    kind, value = kind.strip().lower(), value.strip()
    if not sep or kind not in KINDS or not value:
        return {"type": "manual", "value": spec.strip()}
    if kind == "date" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return {"type": "manual", "value": spec.strip()}
    u = {"type": kind, "value": value}
    if kind == "merged":
        if not store.git(root, "rev-parse", "--git-dir"):
            return {"type": "manual", "value": "branch %s is merged" % value}
        u["seen"] = _branch(root, value)
        u["merged_when_recorded"] = _merged(root, u["seen"])  # a branch with nothing on it yet
    if kind == "tag" and not store.git(root, "rev-parse", "--git-dir"):
        return {"type": "manual", "value": "tag %s exists" % value}
    return u


def describe(u):
    kind, value = u.get("type"), u.get("value", "")
    return {"date": "until %s" % value, "merged": "until branch %s is merged" % value,
            "tag": "until tag %s exists" % value, "exists": "until %s exists" % value,
            "gone": "until %s is gone" % value}.get(kind, "until: %s" % value)


def met(e, root):
    """Why this entry has ended, or None while it is still in force."""
    u = e.get("until")
    if not u:
        return None
    kind, value = u.get("type"), u.get("value", "")
    if kind == "date":
        return "%s has come" % value if store.today() >= value else None
    if kind == "exists":
        return "%s now exists" % value if os.path.exists(os.path.join(root, value)) else None
    if kind == "gone":
        return "%s is gone" % value if not os.path.exists(os.path.join(root, value)) else None
    if kind == "tag":
        return "tag %s exists" % value if store.git(root, "rev-parse", "-q", "--verify", "refs/tags/" + value) else None
    if kind == "merged":
        main = _main(root)
        if main == "HEAD" and store.git(root, "rev-parse", "--abbrev-ref", "HEAD") == value:
            return None
        sha = _branch(root, value)
        if sha:
            if _merged(root, sha) and not (u.get("merged_when_recorded") and sha == u.get("seen")):
                return "branch %s was merged (%s)" % (value, sha[:7])
            return None
        if u.get("seen"):  # the branch existed when this was recorded and has been deleted since
            if _merged(root, u["seen"]) and not u.get("merged_when_recorded"):
                return "branch %s was merged (%s) and deleted" % (value, u["seen"][:7])
            hit = store.git(root, "log", main, "--since", e.get("when", ""), "-i", "--grep", value,
                            "--format=%h %s", "-1")
            if hit and re.search(r"(?i)merge|\(#\d+\)", hit):
                return "branch %s is gone and %s merged it" % (value, hit.split()[0])
    return None


def end_what_is_over(root):
    """Move every entry whose condition is met to ended/. Returns the entries still in force."""
    live = []
    for e in store.load_entries(root):
        reason = met(e, root) if e.get("until") else None
        if reason:
            store.end_entry(root, e, reason)
        else:
            live.append(e)
    return live
