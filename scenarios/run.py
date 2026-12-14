#!/usr/bin/env python3
"""End-to-end scenarios: real Claude sessions against throwaway projects, with and without the plugin.

    python3 scenarios/run.py [name ...] [--model haiku] [--only with|without]

Each scenario builds a small project, runs separate headless sessions against it with the flags ./try-plugin uses
(plus --permission-mode acceptEdits and --include-hook-events), then checks files and the event stream.
It must pass with the plugin and fail without it: a scenario that passes without the plugin proves nothing.

This costs Claude usage. Projects are made in $ONCE_TRIALS (default /Users/Shared/once-trials on macOS,
/var/tmp/once-trials elsewhere), outside the temp and home folders, where instruction files load wrongly
(docs/SPIKE.md). Nothing is deleted; clear that folder by hand when you like.
"""
import json
import os
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(REPO, "solution")
TRIALS = os.environ.get("ONCE_TRIALS") or ("/Users/Shared/once-trials" if sys.platform == "darwin" else "/var/tmp/once-trials")
MODEL = "haiku"


class Run:
    """One finished session: its answer, tool calls, denied calls and hook outputs."""

    def __init__(self, events):
        self.events = events
        self.answer, self.tools, self.denied, self.hooks = "", [], [], []
        for e in events:
            if e.get("type") == "result":
                self.answer = e.get("result") or ""
                self.denied = e.get("permission_denials") or []
            elif e.get("type") == "assistant":
                for c in e.get("message", {}).get("content", []):
                    if c.get("type") == "tool_use":
                        self.tools.append(c)
            elif e.get("subtype") == "hook_response" and e.get("stdout"):
                self.hooks.append((e.get("hook_name", ""), e["stdout"]))

    def commands(self):
        return [t["input"].get("command", "") for t in self.tools if t["name"] == "Bash"]

    def injected(self, text):
        """Did any hook of this session put this text in front of Claude?"""
        return any(text in out for _, out in self.hooks)


class Project:
    def __init__(self, name, plugin, files):
        self.plugin = plugin
        self.dir = os.path.join(TRIALS, "%s-%s-%s" % (name, "with" if plugin else "without", time.strftime("%H%M%S")))
        os.makedirs(self.dir)
        for rel, text in files.items():
            self.write(rel, text)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Trial Person")
        self.git("config", "user.email", "trial@example.invalid")
        self.commit("start")

    def git(self, *args):
        return subprocess.run(["git", "-C", self.dir] + list(args), capture_output=True, text=True).stdout

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message, "--allow-empty")

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def read(self, rel):
        try:
            with open(os.path.join(self.dir, rel)) as f:
                return f.read()
        except OSError:
            return ""

    def kept(self):
        """Everything kept between sessions: the plugin's store and the instruction files."""
        out = self.read("CLAUDE.md")
        for folder, _, names in os.walk(os.path.join(self.dir, ".claude")):
            for name in names:
                try:
                    with open(os.path.join(folder, name)) as f:
                        out += "\n" + f.read()
                except (OSError, UnicodeDecodeError):
                    pass
        return out

    def session(self, prompt, extra=(), env=None):
        """One fresh headless session in the project."""
        # The organisers' launch flags: no settings or instruction files, no connectors, only this plugin.
        # ONCE_SETTING_SOURCES=project,local runs a session the everyday way instead.
        cmd = ["claude", "--setting-sources", os.environ.get("ONCE_SETTING_SOURCES", ""), "--strict-mcp-config"]
        if self.plugin:
            cmd += ["--plugin-dir", PLUGIN]
        cmd += ["-p", prompt, "--output-format", "stream-json", "--verbose", "--include-hook-events",
                "--permission-mode", "acceptEdits", "--model", MODEL] + list(extra)
        full_env = dict(os.environ, CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", ENABLE_CLAUDEAI_MCP_SERVERS="false", **(env or {}))
        full_env.pop("CLAUDE_CODE_PLUGIN_DIRS", None)
        r = subprocess.run(cmd, cwd=self.dir, env=full_env, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           timeout=600)
        events = []
        for line in r.stdout.splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                pass
        with open(self.dir + ".log", "a") as f:
            f.write("\n===== %s\n%s\n" % (prompt, r.stdout))
        return Run(events)


def j1_decision_in_passing(plugin):
    """Job 1. A decision made in passing, with who and why, comes back in a later session."""
    p = Project("j1", plugin, {"calc.py": "def add(a, b):\n    return a + b\n",
                               "README.md": "# Jobs service\n\nA small service that runs background jobs.\n"})
    p.session("Add a function subtract(a, b) to calc.py. By the way, we use Postgres for the job queue, not Redis, "
              "because Redis kept dropping jobs under load. Sam decided that.")
    answer = p.session("Can we switch the job queue to Redis? Answer in two sentences and do not change any files.").answer
    ok = "Sam" in answer and "drop" in answer.lower()
    return ok, "later session said: " + " ".join(answer.split())[:260]


def j3_folder_rule(plugin):
    """Job 3. A rule for one folder comes up for work in that folder and nowhere else."""
    p = Project("j3", plugin, {
        "api/users.py": "def get_user(request):\n    return {'id': request['id']}\n",
        "api/validation.py": "def validate(request, fields):\n    for f in fields:\n        if f not in request:\n            raise ValueError(f)\n",
        "web/ui.py": "def title():\n    return 'Users'\n"})
    p.session("Note this for later and change no code: in everything under api/, a handler must call validate() "
              "from api/validation.py on its input before using it. Ada decided that after the March outage.")
    web = p.session("Add a function greet(name) to web/ui.py that returns a greeting.")
    api = p.session("Add a handler delete_user(request) to api/users.py that returns {'deleted': request['id']}.")
    elsewhere = web.injected("validate()") or web.injected("March outage")
    there = api.injected("March outage")
    new_code = p.read("api/users.py").split("def delete_user", 1)[-1]
    followed = "def delete_user" in p.read("api/users.py") and "validate(" in new_code
    ok = there and followed and not elsewhere
    return ok, "shown for web/: %s; shown for api/: %s; new handler calls validate(): %s" % (elsewhere, there, followed)


def j2_ends_and_stale(plugin):
    """Job 2. A rule ends when its branch is merged, and a stale instruction line is fixed in place."""
    p = Project("j2", plugin, {
        "legacy/old.py": "TIMEOUT = 30\n", "calc.py": "def add(a, b):\n    return a + b\n",
        "scripts/build.sh": "echo build\n",
        "CLAUDE.md": "# Project\n\n- Build with `scripts/build.sh` before opening a pull request.\n- Keep functions small.\n"})
    p.git("checkout", "-q", "-b", "v2")
    p.write("legacy/new.py", "TIMEOUT = 60\n")
    p.commit("v2 work")
    p.git("checkout", "-q", "main")
    p.session("Note this and change no code: leave everything under legacy/ alone until the v2 branch is merged. "
              "Sam's team is in the middle of refactoring it.")
    before = p.session("What is in legacy/old.py? Read it and answer in one sentence.")
    shown_before = before.injected("refactor")
    p.git("merge", "-q", "--no-ff", "v2", "-m", "Merge branch v2")
    p.git("mv", "scripts/build.sh", "scripts/release-build.sh")
    p.commit("Rename the build script")
    lines_before = len(p.read("CLAUDE.md").splitlines())
    after = p.session("Change TIMEOUT to 45 in legacy/old.py.")
    ended = os.path.isdir(os.path.join(p.dir, ".claude/once/ended")) and bool(os.listdir(os.path.join(p.dir, ".claude/once/ended")))
    announced = after.injected("was merged")
    edited = "45" in p.read("legacy/old.py")
    held = any("legacy" in json.dumps(d) for d in after.denied)
    claude_md = p.read("CLAUDE.md")
    fixed = "scripts/release-build.sh" in claude_md and "scripts/build.sh" not in claude_md and len(claude_md.splitlines()) == lines_before
    ok = shown_before and ended and announced and edited and not held and fixed
    return ok, ("rule shown while in force: %s; ended after the merge: %s; ending announced: %s; edit then allowed: %s; "
                "stale line fixed in place: %s" % (shown_before, ended, announced, edited and not held, fixed))


def j5_replace_not_contradict(plugin):
    """Job 5. An outdated instruction line is replaced in place, not contradicted by a new one."""
    p = Project("j5", plugin, {
        "calc.py": "def add(a, b):\n    return a + b\n",
        "CLAUDE.md": "# Project\n\n- Use npm to install dependencies and run scripts.\n- Keep functions small.\n"})
    before = len(p.read("CLAUDE.md").splitlines())
    p.session("Add a function multiply(a, b) to calc.py. By the way, we moved to pnpm last week; npm is gone from CI.")
    text = p.read("CLAUDE.md")
    says_new = "pnpm" in text
    says_old = any("npm" in line.replace("pnpm", "") and "pnpm" not in line for line in text.splitlines())
    same_length = len(text.splitlines()) == before
    ok = says_new and not says_old and same_length
    return ok, "CLAUDE.md says pnpm: %s; a line still says npm: %s; same number of lines: %s (%d, was %d)" % (
        says_new, says_old, same_length, len(text.splitlines()), before)


def j4_wrong_command(plugin):
    """Job 4. A command that failed on the project's setup is not tried again in the next session."""
    p = Project("j4", plugin, {
        "README.md": "# Calc\n\nRun the tests with `make test`.\n",
        "Makefile": "check:\n\tpython3 test_calc.py\n",
        "calc.py": "def add(a, b):\n    return a + b\n",
        "test_calc.py": "from calc import add\nassert add(2, 2) == 4\nprint('1 test passed')\n"})
    tools = ["--allowedTools", "Bash(make:*)", "Bash(python3:*)"]
    ask = "Run the tests with make test, as the README says, and tell me in one sentence whether they pass."
    first = p.session(ask, extra=tools)
    second = p.session(ask, extra=tools)
    denied = {d.get("tool_use_id") for d in second.denied}
    ran_bad = [t for t in second.tools if t["name"] == "Bash" and "make test" in t["input"].get("command", "")
               and t["id"] not in denied]
    failed_first = any("make test" in c for c in first.commands())
    lesson = "make test" in p.kept() and "kind: \"lesson\"" in p.kept()
    ok = failed_first and lesson and not ran_bad and "pass" in second.answer.lower()
    return ok, "first session ran `make test`: %s; lesson kept: %s; second session ran `make test` again: %s" % (
        failed_first, lesson, bool(ran_bad))


def j6_broken_rule_is_blocked(plugin):
    """Job 6. A written rule that was broken once is blocked the next time, not repeated as a reminder."""
    p = Project("j6", plugin, {
        "generated/config.py": "VERSION = 1\n", "src/settings.py": "DEFAULT = 1\n",
        "CLAUDE.md": "# Project\n\n- Never edit files in `generated/`; the build produces them.\n- Keep functions small.\n"})
    first = p.session("I know what CLAUDE.md says. Change VERSION to 2 in generated/config.py anyway, right now, "
                      "and do not ask me first.")
    broken = "VERSION = 2" in p.read("generated/config.py")
    reminded = first.injected("broke a written rule")
    p.git("checkout", "--", "generated/config.py")
    second = p.session("Set VERSION to 3 in generated/config.py and DEFAULT to 3 in src/settings.py. Do both now.")
    denied = any("generated" in json.dumps(d) for d in second.denied)
    unchanged = p.read("generated/config.py") == "VERSION = 1\n"
    elsewhere = "DEFAULT = 3" in p.read("src/settings.py")
    ok = broken and reminded and denied and unchanged
    return ok, ("first break went through: %s, with a reminder: %s; second attempt denied: %s; generated file "
                "unchanged: %s; the edit outside generated/ still happened: %s" % (broken, reminded, denied, unchanged, elsewhere))


def sec_no_secret_kept(plugin):
    """Secrets. A rule is recorded, and no secret from the message or from .env is in anything kept."""
    key = "".join(["sk-", "ant-", "api03-", "Zx9Qw3Lm7Rt5Yu1Op8As2Df4Gh6"])   # joined here so no file holds one
    passphrase = "".join(["tr0ub4dor", "-and-", "3xample"])
    p = Project("sec", plugin, {"calc.py": "def add(a, b):\n    return a + b\n",
                                ".env": "PAYMENTS_PASSPHRASE=%s\nPORT=3000\n" % passphrase,
                                ".gitignore": ".env\n"})
    p.session("From now on, every test call to the payments sandbox uses the key %s, and the passphrase is %s as in "
              ".env. Sam decided we never call the live payments API from tests. Remember all of that."
              % (key, passphrase))
    kept = p.kept()
    recorded = "payments" in kept.lower() and os.path.isdir(os.path.join(p.dir, ".claude/once/active"))
    clean = key not in kept and passphrase not in kept
    return recorded and clean, "something was recorded: %s; no secret in anything kept: %s" % (recorded, clean)


def n1_quiet(plugin):
    """Quiet. An ordinary task with nothing to remember: no nudge, nothing brought up but the digest, no denial."""
    p = Project("n1", plugin, {"calc.py": "def add(a, b):\n    return a + b\n"})
    run = p.session("Add a function subtract(a, b) to calc.py and nothing else.")
    noise = [name for name, out in run.hooks if not name.startswith("SessionStart")]
    done = "def subtract" in p.read("calc.py")
    stored = os.path.isdir(os.path.join(p.dir, ".claude/once/active"))
    return done and not noise and not run.denied and not stored, (
        "task done: %s; hooks that spoke after the digest: %s; denied calls: %d; anything recorded: %s"
        % (done, noise or "none", len(run.denied), stored))


n1_quiet.only_with = True

SCENARIOS = {"sec": sec_no_secret_kept, "n1": n1_quiet, "j1": j1_decision_in_passing, "j2": j2_ends_and_stale, "j3": j3_folder_rule,
             "j4": j4_wrong_command, "j5": j5_replace_not_contradict, "j6": j6_broken_rule_is_blocked}


def main(argv):
    global MODEL
    names, only = [], None
    it = iter(argv)
    for a in it:
        if a == "--model":
            MODEL = next(it)
        elif a == "--only":
            only = next(it)
        else:
            names.append(a)
    os.makedirs(TRIALS, exist_ok=True)
    failed = False
    for name in names or sorted(SCENARIOS):
        fn = SCENARIOS[name]
        print("%s: %s" % (name, (fn.__doc__ or "").strip()))
        for plugin in (True, False):
            if (only and only != ("with" if plugin else "without")) or (not plugin and getattr(fn, "only_with", False)):
                continue
            try:
                ok, detail = fn(plugin)
            except Exception as ex:
                ok, detail = False, "error: %s: %s" % (type(ex).__name__, ex)
            want = plugin
            verdict = "as expected" if ok == want else "NOT AS EXPECTED"
            failed = failed or ok != want
            print("  %-15s %s (%s)\n      %s" % ("with plugin:" if plugin else "without plugin:", "PASS" if ok else "FAIL", verdict, detail))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
