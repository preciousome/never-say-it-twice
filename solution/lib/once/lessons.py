"""Lessons: how the project really works, learnt from a command that failed and the one that worked instead."""
import re

from . import store

# Failures that say something about the project's setup. A failing test or a compile error is not one of them:
# that is the work itself going wrong, not a wrong idea of how the project is run.
SETUP_FAILURE = re.compile(
    r"(?i)command not found|: not found|no such file or directory|missing script|ERR_PNPM_NO_SCRIPT"
    r"|no rule to make target|cannot find module|ModuleNotFoundError|no module named|ECONNREFUSED"
    r"|connection refused|could not connect|is not recognized|unknown command|no such command|is not installed"
    r"|executable file not found|unrecognized (?:option|argument)|no such option|not a git repository"
    r"|permission denied|^exit code 12[67]\b")
EVERYDAY = {"ls", "cat", "cd", "pwd", "echo", "git", "grep", "rg", "find", "head", "tail", "which", "once", "sed",
            "awk", "mkdir", "touch", "rm", "cp", "mv", "wc", "sort", "test", "true", "type", "command", "env",
            "printenv", "export", "file", "stat", "tree", "diff", "chmod", "date"}


def setup_failure(error):
    """The line of an error that shows a setup failure, or None if it is some other kind of failure."""
    for line in (error or "").splitlines():
        if SETUP_FAILURE.search(line) and not re.fullmatch(r"(?i)exit code \d+", line.strip()):
            return " ".join(line.split())[:160]
    return "exit code 127" if re.match(r"(?i)exit code 12[67]\b", error or "") else None


def normal(command):
    return " ".join((command or "").split())


def is_everyday(command):
    first = normal(command).split(" ")[0].rsplit("/", 1)[-1] if normal(command) else ""
    return first in EVERYDAY or not first


def main_step(command):
    """The step of a chained command that a lesson is about: the last one that is not an everyday command.

    "cat Makefile; echo ---; make test 2>&1" -> "make test". Returns "" when every step is an everyday command."""
    steps = [s.strip() for s in re.split(r"&&|\|\||;|\||\n", command or "")]
    steps = [re.sub(r"\s*\d?>&?\d?\s*\S*\s*$", "", s).strip() for s in steps]
    steps = [normal(s.strip("() ")) for s in steps if s and not is_everyday(s.strip("() "))]
    return steps[-1] if steps else ""


def runs(command, tried):
    """Does a Bash command run the command a lesson is about, alone or as one step of a chain?"""
    tried = normal(tried)
    if not tried:
        return False
    for step in re.split(r"&&|\|\||;|\|", normal(command)):
        step = step.strip("() ")
        if step == tried or step.startswith(tried + " "):
            return True
    return False


def lessons(root):
    return [e for e in store.load_entries(root) if e.get("kind") == "lesson"]


def one_line(e):
    return "`%s` fails here (%s); what works: `%s` (learnt %s) [%s]" % (
        e.get("tried"), e.get("error") or "it failed", e.get("works"), e.get("when"), e["id"])
