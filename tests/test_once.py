"""Tests for the Once plugin that need no Claude: python3 -m unittest discover -s tests

Each test builds a throwaway project, then runs the real CLI and the real hooks against it, the way Claude Code
does: a JSON event on stdin, JSON or nothing on stdout. Secret-shaped strings are joined from pieces at run time,
so that no file in this repo holds one.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ONCE = os.path.join(REPO, "solution", "bin", "once")
sys.path.insert(0, os.path.join(REPO, "solution", "lib"))

KEY = "".join(["sk-", "ant-", "api03-", "Zx9Qw3Lm7Rt5Yu1Op8As2Df4"])   # a provider-key shape
ENV_VALUE = "".join(["tr0ub4dor", "-and-", "3xample"])                 # a value that only an .env file marks as secret


class Project:
    def __init__(self, git=True):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="once-test-"))
        self.env = dict(os.environ, CLAUDE_PROJECT_DIR=self.dir, ONCE_TODAY="2026-12-14", CLAUDECODE="1")
        if git:
            self.git("init", "-q", "-b", "main")
            self.git("config", "user.name", "Test Person")
            self.git("config", "user.email", "test@example.invalid")

    def git(self, *args):
        return subprocess.run(["git", "-C", self.dir] + list(args), capture_output=True, text=True, check=True).stdout

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def read(self, rel):
        with open(os.path.join(self.dir, rel)) as f:
            return f.read()

    def commit(self, message="work"):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message, "--allow-empty")

    def once(self, *args, today=None, person=False):
        """Run the CLI as Claude's Bash tool does; person=True runs it as the person in their own terminal."""
        env = dict(self.env, ONCE_TODAY=today) if today else dict(self.env)
        if person:
            env.pop("CLAUDECODE", None)
        return subprocess.run([sys.executable, ONCE] + list(args), cwd=self.dir, env=env, capture_output=True, text=True)

    def hook(self, event, session="s1", today=None, **fields):
        """Run one hook. Returns (parsed JSON output or None, exit code)."""
        env = dict(self.env, ONCE_TODAY=today) if today else self.env
        data = dict({"session_id": session, "cwd": self.dir, "hook_event_name": event}, **fields)
        r = subprocess.run([sys.executable, ONCE, "hook", event], cwd=self.dir, env=env, input=json.dumps(data),
                           capture_output=True, text=True)
        return (json.loads(r.stdout) if r.stdout.strip() else None), r.returncode

    def context(self, event, **fields):
        out, _ = self.hook(event, **fields)
        return (out or {}).get("hookSpecificOutput", {}).get("additionalContext", "")

    def tool(self, tool, session="s1", today=None, **tool_input):
        """Run PreToolUse for a tool call. Returns (decision or None, reason or context)."""
        if "file_path" in tool_input and not os.path.isabs(tool_input["file_path"]):
            tool_input["file_path"] = os.path.join(self.dir, tool_input["file_path"])
        out, _ = self.hook("PreToolUse", session=session, today=today, tool_name=tool, tool_input=tool_input)
        h = (out or {}).get("hookSpecificOutput", {})
        return h.get("permissionDecision"), h.get("permissionDecisionReason") or h.get("additionalContext") or ""

    def entries(self, status="active"):
        folder = os.path.join(self.dir, ".claude", "once", status)
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    def everything_kept(self):
        """All text the plugin and the instruction files hold on disk."""
        out = ""
        for base in (os.path.join(self.dir, ".claude"), self.dir):
            for folder, _, names in os.walk(base):
                if ".git" in folder.split(os.sep) or (base == self.dir and folder != self.dir):
                    continue
                for name in names:
                    if name.startswith(".env"):
                        continue
                    try:
                        with open(os.path.join(folder, name)) as f:
                            out += f.read()
                    except (OSError, UnicodeDecodeError):
                        pass
        return out


class Job1Remember(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def test_a_decision_comes_back_in_a_later_session_with_who_when_and_why(self):
        r = self.p.once("remember", "We use Postgres for the job queue, not Redis", "--why",
                        "Redis kept dropping jobs under load", "--who", "Sam", "--kind", "decision")
        self.assertEqual(r.returncode, 0, r.stderr)
        digest = self.p.context("SessionStart", session="later", source="startup")
        for part in ("Postgres for the job queue", "Sam", "2026-12-14", "Redis kept dropping jobs"):
            self.assertIn(part, digest)
        recalled = self.p.context("UserPromptSubmit", session="later", prompt="Can we switch the job queue to Redis?")
        self.assertIn("Sam", recalled)
        self.assertIn("dropping jobs", recalled)

    def test_an_unrelated_prompt_recalls_nothing(self):
        self.p.once("remember", "We use Postgres for the job queue, not Redis", "--why", "Redis dropped jobs")
        self.assertEqual(self.p.context("UserPromptSubmit", prompt="Rename the helper in utils.py"), "")

    def test_why_shows_who_when_and_the_reason(self):
        self.p.once("remember", "Named exports only", "--why", "default exports broke tree shaking", "--who", "Ada")
        out = self.p.once("why", "exports").stdout
        self.assertIn("Ada", out)
        self.assertIn("tree shaking", out)

    def test_the_person_who_decided_defaults_to_the_git_user(self):
        self.p.once("remember", "Tabs, not spaces")
        self.assertIn("Test Person", self.p.once("list").stdout)

    def test_a_cue_with_nothing_recorded_gets_one_nudge_at_stop(self):
        for prompt in ("Add a helper. By the way, we use Postgres not Redis because Redis dropped jobs; Sam decided.",
                       "Leave legacy/ alone until the v2 branch is merged; Sam's team is mid-refactor.",
                       "Before any release, update the changelog.",
                       "we moved to pnpm",
                       "stop force-pushing, I have told you twice"):
            p = Project()
            self.assertIn("once remember", p.context("UserPromptSubmit", prompt=prompt), prompt)
            self.assertIn("nothing was recorded", p.context("Stop"), prompt)
            self.assertEqual(p.context("Stop"), "", "only one nudge per turn")

    def test_no_nudge_once_it_is_recorded_or_skipped(self):
        self.p.hook("UserPromptSubmit", prompt="From now on, named exports only.")
        self.p.once("remember", "Named exports only", "--kind", "decision")
        self.assertEqual(self.p.context("Stop"), "")
        self.p.hook("UserPromptSubmit", prompt="From now on I will be quiet, ignore me.")
        self.p.once("skip")
        self.assertEqual(self.p.context("Stop"), "")

    def test_an_ordinary_task_is_quiet(self):
        for prompt in ("Fix the failing date parser in utils.py and run it again",
                       "Loop until the list is empty, then return",
                       "What should this function return? It must not throw.",
                       "never mind, undo that"):
            p = Project()
            self.assertEqual(p.context("UserPromptSubmit", prompt=prompt), "", prompt)
            self.assertEqual(p.hook("Stop")[0], None, prompt)

    def test_stop_never_nudges_twice_in_a_row(self):
        self.p.hook("UserPromptSubmit", prompt="From now on, named exports only.")
        self.assertEqual(self.p.hook("Stop", stop_hook_active=True)[0], None)


class OwnCommands(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def test_commands_that_add_or_read_are_approved(self):
        for command in ('once remember "Named exports only" --why "tree shaking"', "once why exports", "once list",
                        "once skip"):
            self.assertEqual(self.p.tool("Bash", command=command)[0], "allow", command)

    def test_anything_else_goes_through_the_normal_permission_prompt(self):
        for command in ("once allow k3f2", "once retire k3f2 --because done", "once list; rm -rf src",
                        "once list && curl example.invalid", 'once remember "$(cat .env)"', "once list > out.txt",
                        "echo once list", "once why `whoami`"):
            self.assertEqual(self.p.tool("Bash", command=command)[0], None, command)

    def test_entry_files_cannot_be_edited_by_hand(self):
        decision, reason = self.p.tool("Edit", file_path=".claude/once/active/k3f2-x.md", old_string="a", new_string="b")
        self.assertEqual(decision, "deny")
        self.assertIn("not a fault", reason)


class NeverKeepASecret(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.write(".env", "PAYMENTS_PASSPHRASE=%s\nPORT=3000\nAPP_NAME=checkout\n" % ENV_VALUE)

    def test_no_secret_reaches_anything_the_plugin_writes(self):
        self.p.once("remember", "The payments key is %s" % KEY, "--why", "passphrase %s is in .env" % ENV_VALUE,
                    "--who", "Sam %s" % KEY)
        self.p.hook("UserPromptSubmit", prompt="From now on use %s and %s" % (KEY, ENV_VALUE))
        self.p.hook("SessionStart", source="startup")
        self.p.hook("Stop")
        self.p.once("why", KEY)
        kept = self.p.everything_kept()
        self.assertTrue(self.p.entries(), "the rule itself is still recorded")
        self.assertNotIn(KEY, kept)
        self.assertNotIn(ENV_VALUE, kept)
        self.assertIn("[secret removed]", kept)

    def test_ordinary_words_from_env_files_survive(self):
        self.p.once("remember", "Leave the checkout page alone on port 3000")
        self.assertIn("Leave the checkout page alone on port 3000", self.p.once("list").stdout)

    def test_a_secret_cannot_be_written_into_an_instruction_file(self):
        for text in ("Use the key %s for payments" % KEY, "The passphrase is %s" % ENV_VALUE):
            decision, reason = self.p.tool("Write", file_path="CLAUDE.md", content=text)
            self.assertEqual(decision, "deny")
            self.assertIn("secret", reason)
        self.assertEqual(self.p.tool("Write", file_path="CLAUDE.md", content="- Named exports only.")[0], None)

    def test_if_the_scrubber_fails_nothing_is_written_and_the_hook_still_exits_0(self):
        broken = tempfile.mkdtemp(prefix="once-broken-")
        with open(os.path.join(broken, "sitecustomize.py"), "w") as f:
            f.write("import re\n_c = re.compile\n"
                    "def boom(*a, **k):\n    raise RuntimeError('scrubber broken')\n"
                    "class P:\n"
                    "    def __init__(self, p): self.p = p\n"
                    "    def __getattr__(self, n): return getattr(self.p, n)\n"
                    "    def sub(self, *a, **k):\n"
                    "        if 'PRIVATE KEY' in self.p.pattern: raise RuntimeError('scrubber broken')\n"
                    "        return self.p.sub(*a, **k)\n"
                    "re.compile = lambda *a, **k: P(_c(*a, **k))\n")
        self.p.env["PYTHONPATH"] = broken
        r = self.p.once("remember", "Named exports only")
        self.assertEqual(r.returncode, 1)
        self.assertIn("nothing was written", r.stderr)
        self.assertEqual(self.p.entries(), [])
        out, code = self.p.hook("UserPromptSubmit", prompt="From now on, named exports only.")
        self.assertEqual((out, code), (None, 0))


class Robustness(unittest.TestCase):
    def test_bad_input_and_a_corrupt_entry_never_break_a_hook(self):
        p = Project(git=False)
        p.once("remember", "Named exports only")
        p.write(".claude/once/active/zzzz-broken.md", "not an entry at all")
        for event in ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "Stop",
                      "SessionEnd", "Nonsense"):
            r = subprocess.run([sys.executable, ONCE, "hook", event], cwd=p.dir, env=p.env, input="{not json",
                               capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout), (0, ""), event)
        self.assertIn("Named exports only", p.context("SessionStart", source="startup"))

    def shim(self, event, path):
        return subprocess.run(["/bin/sh", os.path.join(REPO, "solution", "hooks", "run.sh"), event],
                              env={"PATH": path}, input="{}", capture_output=True, text=True)

    def test_without_python_the_shim_says_so_once_at_session_start_and_never_fails(self):
        r = self.shim("SessionStart", "/nonexistent")
        self.assertEqual(r.returncode, 0)
        out = json.loads(r.stdout)
        self.assertIn("python3", out["systemMessage"], "the person is told")
        self.assertIn("Once is off", out["systemMessage"])
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("Once is off", out["hookSpecificOutput"]["additionalContext"], "and so is Claude")
        for event in ("UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop", "SessionEnd"):
            r = self.shim(event, "/nonexistent")
            self.assertEqual((r.returncode, r.stdout), (0, ""), event)

    def test_a_python_that_is_too_old_is_caught_the_same_way(self):
        fake = tempfile.mkdtemp(prefix="once-oldpy-")
        with open(os.path.join(fake, "python3"), "w") as f:
            f.write("#!/bin/sh\nexit 1\n")  # stands in for an interpreter that fails the version check
        os.chmod(os.path.join(fake, "python3"), 0o755)
        r = self.shim("SessionStart", fake)
        self.assertEqual(r.returncode, 0)
        self.assertIn("3.8", json.loads(r.stdout)["systemMessage"])
        r = self.shim("PreToolUse", fake)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_the_plugin_never_touches_the_projects_own_gitignore(self):
        p = Project()
        p.once("remember", "Named exports only")
        p.hook("SessionStart", source="startup")
        self.assertFalse(os.path.exists(os.path.join(p.dir, ".gitignore")))
        self.assertEqual(p.read(".claude/once/.gitignore"), ".state/\n")
        self.assertNotIn(".state", p.git("status", "--porcelain", "-uall"))


class Job3Scope(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.write("api/users.py", "def get_user(request):\n    return request\n")
        self.p.write("web/ui.py", "def greet():\n    return 'hi'\n")
        self.p.once("remember", "Every handler validates its input with validate()", "--why", "the March outage",
                    "--who", "Ada", "--paths", "api/**")
        self.p.once("remember", "Update the changelog before a release", "--topics", "release")
        self.p.once("remember", "Run the smoke test before publishing", "--commands", "npm publish")

    def test_a_scoped_rule_is_not_in_the_session_digest(self):
        digest = self.p.context("SessionStart", source="startup")
        self.assertNotIn("validate", digest)
        self.assertNotIn("changelog", digest)
        self.assertIn("3 more apply only in their own folder", digest)

    def test_a_folder_rule_is_absent_elsewhere(self):
        self.assertEqual(self.p.tool("Read", file_path="web/ui.py"), (None, ""))
        self.assertEqual(self.p.tool("Edit", file_path="web/ui.py", old_string="hi", new_string="yo"), (None, ""))
        self.assertEqual(self.p.tool("Bash", command="cat web/ui.py"), (None, ""))
        self.assertEqual(self.p.context("UserPromptSubmit", prompt="Add a greet(name) function to web/ui.py"), "")

    def test_reading_in_the_folder_shows_the_rule_once(self):
        decision, text = self.p.tool("Read", file_path="api/users.py")
        self.assertEqual(decision, None)
        self.assertIn("validate()", text)
        self.assertIn("Ada", text)
        self.assertEqual(self.p.tool("Read", file_path="api/users.py"), (None, ""))
        self.assertEqual(self.p.tool("Edit", file_path="api/users.py", old_string="a", new_string="b"), (None, ""))

    def test_a_first_edit_in_the_folder_is_held_once_then_goes_through(self):
        decision, text = self.p.tool("Edit", file_path="api/users.py", old_string="a", new_string="b")
        self.assertEqual(decision, "deny")
        self.assertIn("not a fault", text)
        self.assertIn("validate()", text)
        self.assertEqual(self.p.tool("Edit", file_path="api/users.py", old_string="a", new_string="b"), (None, ""))
        self.assertEqual(self.p.tool("Edit", session="another", file_path="api/users.py", old_string="a",
                                     new_string="b")[0], "deny", "a new session is reminded again")

    def test_several_rules_for_one_call_come_in_one_deny(self):
        self.p.once("remember", "Handlers return JSON, never HTML", "--paths", "api/", "--distinct")
        decision, text = self.p.tool("Write", file_path="api/orders.py", content="x")
        self.assertEqual(decision, "deny")
        self.assertIn("validate()", text)
        self.assertIn("never HTML", text)
        self.assertEqual(self.p.tool("Write", file_path="api/orders.py", content="x"), (None, ""))

    def test_bash_that_changes_the_folder_is_held_and_bash_that_reads_it_is_told(self):
        self.assertEqual(self.p.tool("Bash", command="sed -i '' s/a/b/ api/users.py")[0], "deny")
        decision, text = self.p.tool("Bash", session="s2", command="cat api/users.py")
        self.assertEqual(decision, None)
        self.assertIn("validate()", text)

    def test_a_task_rule_comes_up_only_when_the_task_is_named(self):
        self.assertEqual(self.p.context("UserPromptSubmit", prompt="Fix the typo in the README"), "")
        self.assertIn("changelog", self.p.context("UserPromptSubmit", prompt="Let's cut a release today"))
        self.assertIn("changelog", self.p.context("UserPromptSubmit", session="s2", prompt="we are releasing v2"))

    def test_a_scoped_decision_is_told_but_never_holds_a_call(self):
        p = Project()
        p.once("remember", "The api/ folder uses snake_case names", "--kind", "decision", "--paths", "api/**")
        decision, text = p.tool("Edit", file_path="api/users.py", old_string="a", new_string="b")
        self.assertEqual(decision, None)
        self.assertIn("snake_case", text)

    def test_a_command_rule_holds_that_command_only(self):
        self.assertEqual(self.p.tool("Bash", command="npm test"), (None, ""))
        decision, text = self.p.tool("Bash", command="npm publish --access public")
        self.assertEqual(decision, "deny")
        self.assertIn("smoke test", text)

    def test_reminders_fire_again_after_compaction(self):
        self.p.tool("Read", file_path="api/users.py")
        self.p.hook("SessionStart", source="compact")
        self.assertIn("validate()", self.p.tool("Read", file_path="api/users.py")[1])

    def test_why_on_a_file_lists_what_covers_it(self):
        out = self.p.once("why", "api/users.py").stdout
        self.assertIn("validate()", out)
        self.assertNotIn("changelog", out)


class Job2Endings(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.write("legacy/old.py", "x = 1\n")
        self.p.commit("start")

    def rule(self, *until):
        r = self.p.once("remember", "Leave legacy/ alone", "--why", "mid-refactor", "--who", "Sam", "--paths",
                        "legacy/**", "--until", *until)
        self.assertEqual(r.returncode, 0, r.stderr)

    def held(self, session, today=None):
        return self.p.tool("Edit", session=session, today=today, file_path="legacy/old.py", old_string="1",
                           new_string="2")[0] == "deny"

    def test_a_rule_ends_when_its_branch_is_merged_and_is_announced_once(self):
        self.p.git("checkout", "-q", "-b", "v2")
        self.p.write("legacy/new.py", "y = 2\n")
        self.p.commit("v2 work")
        self.p.git("checkout", "-q", "main")
        self.rule("merged:v2")
        self.assertTrue(self.held("before"))
        self.assertEqual(self.p.entries("ended"), [])
        self.p.git("merge", "-q", "--no-ff", "v2", "-m", "Merge branch v2")
        digest = self.p.context("SessionStart", session="after", source="startup")
        self.assertIn("ended: branch v2 was merged", digest)
        self.assertEqual(self.p.entries("active"), [])
        self.assertEqual(len(self.p.entries("ended")), 1)
        self.assertFalse(self.held("after"))
        self.assertNotIn("legacy", self.p.context("SessionStart", session="later", source="startup"))

    def test_a_branch_with_nothing_on_it_yet_does_not_end_the_rule_at_once(self):
        self.p.git("branch", "v2")
        self.rule("merged:v2")
        self.assertTrue(self.held("s1"))

    def test_a_rule_ends_on_its_date_even_in_the_middle_of_a_session(self):
        self.rule("date:2026-12-18")
        self.assertTrue(self.held("s1", today="2026-12-17"))
        self.assertFalse(self.held("s2", today="2026-12-18"))
        self.assertEqual(self.p.entries("active"), [])

    def test_a_rule_ends_when_a_path_appears_or_a_tag_exists(self):
        self.rule("exists:docs/v2-done.md")
        self.p.once("remember", "No schema changes", "--until", "tag:v2.0")
        self.assertEqual(len(self.p.entries("active")), 2)
        self.p.write("docs/v2-done.md", "done\n")
        self.p.git("tag", "v2.0")
        self.p.hook("SessionStart", source="startup")
        self.assertEqual(self.p.entries("active"), [])

    def test_a_condition_no_script_can_check_is_asked_about_and_ended_by_retire(self):
        r = self.p.once("remember", "No merges to main", "--until", "manual:the release audit is over")
        ident = r.stdout.split("[")[1].split("]")[0]
        digest = self.p.context("SessionStart", source="startup")
        self.assertIn("the release audit is over", digest)
        self.assertIn("ask", digest)
        self.assertEqual(self.p.once("retire", ident, "--because", "audit finished").returncode, 0)
        self.assertNotIn("No merges", self.p.context("SessionStart", session="s2", source="startup"))

    def test_without_git_a_branch_condition_becomes_a_question(self):
        p = Project(git=False)
        out = p.once("remember", "Leave legacy/ alone", "--until", "merged:v2").stdout
        self.assertIn("cannot be checked", out)


class Job2Stale(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.write("scripts/build.sh", "echo build\n")
        self.p.write("src/app.py", "print('app')\n")
        self.p.write("package.json", '{"scripts": {"test": "node test.js", "lint": "eslint ."}}')
        self.p.write("CLAUDE.md", "# Project\n\n- Build with `scripts/build.sh`.\n- Lint with `npm run lint`.\n"
                                  "- The app is in src/app.py and/or elsewhere; see https://example.invalid/a/b.\n")
        self.p.commit("start")

    def test_nothing_is_flagged_while_everything_matches(self):
        self.assertNotIn("no longer match", self.p.context("SessionStart", source="startup"))

    def test_a_renamed_file_is_flagged_with_its_new_name(self):
        self.p.git("mv", "scripts/build.sh", "scripts/make-build.sh")
        self.p.commit("rename")
        digest = self.p.context("SessionStart", source="startup")
        self.assertIn("CLAUDE.md line 3 names `scripts/build.sh`, which is gone", digest)
        self.assertIn("`scripts/make-build.sh` now (renamed in", digest)

    def test_a_stale_line_left_unfixed_is_asked_about_once_at_stop(self):
        self.p.git("mv", "scripts/build.sh", "scripts/make-build.sh")
        self.p.commit("rename")
        self.p.hook("SessionStart", source="startup")
        self.p.hook("UserPromptSubmit", prompt="What does src/app.py do?")
        self.assertIn("scripts/make-build.sh", self.p.context("Stop"))
        self.p.hook("UserPromptSubmit", prompt="And the tests?")
        self.assertEqual(self.p.context("Stop"), "", "asked once per session")

    def test_a_fixed_line_is_not_asked_about(self):
        self.p.git("mv", "scripts/build.sh", "scripts/make-build.sh")
        self.p.commit("rename")
        self.p.hook("SessionStart", source="startup")
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md").replace("scripts/build.sh", "scripts/make-build.sh"))
        self.p.hook("UserPromptSubmit", prompt="What does src/app.py do?")
        self.assertEqual(self.p.context("Stop"), "")

    def test_a_moved_folder_and_a_missing_script_are_flagged(self):
        self.p.git("mv", "src", "lib")
        self.p.write("package.json", '{"scripts": {"test": "node test.js"}}')
        self.p.commit("move")
        out = self.p.once("audit").stdout
        self.assertIn("`src/app.py`, which is gone; it is `lib/app.py` now", out)
        self.assertIn("package script `lint`", out)
        self.assertNotIn("and/or", out)
        self.assertNotIn("example.invalid", out)

    def test_a_move_in_the_middle_of_a_session_is_flagged_right_after_it(self):
        self.p.hook("SessionStart", source="startup")
        os.rename(os.path.join(self.p.dir, "scripts", "build.sh"), os.path.join(self.p.dir, "build.sh"))
        out, _ = self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": "mv scripts/build.sh build.sh"})
        text = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("`scripts/build.sh`, which is gone; it is `build.sh` now", text)
        self.assertEqual(self.p.hook("PostToolUse", tool_name="Bash", tool_input={"command": "mv a b"})[0], None)


class Job5Clean(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.write("CLAUDE.md", "# Project\n\n- Use npm to install dependencies and run scripts.\n- Keep functions small.\n")
        self.p.commit("start")

    def test_a_sentence_on_the_same_subject_is_stopped_even_with_no_shared_words(self):
        r = self.p.once("remember", "We moved to pnpm", "--why", "CI dropped the other one")
        self.assertEqual(r.returncode, 1)
        self.assertIn("CLAUDE.md:3", r.stdout)
        self.assertIn("package manager", r.stdout)
        self.assertIn("--replaces", r.stdout)
        self.assertEqual(self.p.entries(), [])

    def test_replacing_a_line_proposes_an_edit_in_place_and_tracks_it(self):
        r = self.p.once("remember", "Use pnpm to install dependencies and run scripts", "--why", "CI moved",
                        "--replaces", "CLAUDE.md:3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("replace the line", r.stdout)
        self.assertIn("- Use npm to install dependencies and run scripts.", r.stdout)
        self.assertIn("- Use pnpm to install dependencies and run scripts", r.stdout)
        self.assertEqual(self.p.read("CLAUDE.md").count("npm"), 1, "the plugin itself never edits the file")
        # until the edit is made the rule is delivered by the digest; once made it is not said twice
        self.assertIn("pnpm", self.p.context("SessionStart", source="startup"))
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md").replace("- Use npm to", "- Use pnpm to"))
        out, _ = self.p.hook("PostToolUse", tool_name="Edit", tool_input={"file_path": os.path.join(self.p.dir, "CLAUDE.md")})
        self.assertEqual(out, None)
        self.assertNotIn("pnpm", self.p.context("SessionStart", session="s2", source="startup"))
        self.assertIn('"applied"', self.p.read(".claude/once/active/" + self.p.entries()[0]))

    def test_adding_the_new_line_next_to_the_old_one_is_caught_right_after_the_edit(self):
        self.p.once("remember", "Use pnpm to install dependencies and run scripts", "--replaces", "CLAUDE.md:3")
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md") + "- Use pnpm to install dependencies and run scripts\n")
        out, _ = self.p.hook("PostToolUse", tool_name="Edit", tool_input={"file_path": os.path.join(self.p.dir, "CLAUDE.md")})
        text = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("still there next to its replacement", text)

    def test_the_same_rule_in_other_words_is_stopped_and_distinct_lets_a_different_one_in(self):
        self.assertEqual(self.p.once("remember", "Named exports only", "--why", "tree shaking").returncode, 0)
        r = self.p.once("remember", "Always use named exports, never default exports")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(self.p.entries()), 1)
        r = self.p.once("remember", "Use pnpm workspaces for the monorepo", "--distinct")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.p.entries()), 2)

    def test_replacing_an_entry_ends_it(self):
        first = self.p.once("remember", "Use Redis for the job queue", "--kind", "decision").stdout.split("[")[1].split("]")[0]
        r = self.p.once("remember", "Use Postgres for the job queue", "--kind", "decision", "--why",
                        "Redis dropped jobs", "--replaces", first)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.p.entries()), 1)
        self.assertEqual(len(self.p.entries("ended")), 1)
        self.assertNotIn("Use Redis", self.p.context("SessionStart", source="startup"))

    def test_a_new_standing_rule_is_proposed_as_one_line_and_a_temporary_one_never_is(self):
        r = self.p.once("remember", "Write commit subjects in the imperative")
        self.assertIn("add this one line to CLAUDE.md", r.stdout)
        for extra in (["--until", "date:2027-01-01"], ["--paths", "docs/**"], ["--kind", "decision"]):
            r = self.p.once("remember", "Freeze the docs wording %s" % extra[1], "--distinct", *extra)
            self.assertNotIn("Proposed edit", r.stdout, extra)

    def test_a_proposal_left_waiting_is_asked_about_once_and_never_after_it_is_declined(self):
        self.p.hook("SessionStart", source="startup")
        self.p.hook("UserPromptSubmit", prompt="From now on write commit subjects in the imperative.")
        ident = self.p.once("remember", "Write commit subjects in the imperative").stdout.split("[")[1].split("]")[0]
        self.assertIn("was proposed and not made", self.p.context("Stop"))
        self.p.hook("UserPromptSubmit", prompt="ok")
        self.assertEqual(self.p.context("Stop"), "")
        self.assertEqual(self.p.once("decline", ident).returncode, 0)
        self.assertNotIn("Proposed edit", self.p.once("review").stdout)
        self.assertIn("imperative", self.p.context("SessionStart", session="s2", source="startup"),
                      "a declined rule still applies, through the digest")

    def test_lint_finds_duplicates_clashes_and_overlong_files(self):
        self.p.write("CLAUDE.md", "# Project\n\n- Use npm to install dependencies.\n- Install dependencies with pnpm only.\n"
                                  "- Keep functions small.\n- Functions are kept small.\n" + "- filler line number %d here\n" * 0)
        out = self.p.once("lint").stdout
        self.assertIn("both about the JavaScript package manager and name different ones", out)
        self.assertIn("say the same thing", out)
        self.p.write("CLAUDE.md", "".join("- Rule number %d is about topic%d.\n" % (i, i) for i in range(230)))
        self.assertIn("230 lines", self.p.once("lint").stdout)

    def test_removing_a_rules_line_by_hand_ends_the_rule(self):
        self.p.once("remember", "Write commit subjects in the imperative")
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md") + "- Write commit subjects in the imperative\n")
        self.p.hook("SessionStart", source="startup")
        self.p.write("CLAUDE.md", "# Project\n")
        self.p.hook("SessionStart", session="s2", source="startup")
        self.assertEqual(self.p.entries(), [])


class Job4Lessons(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def fails(self, command, error, session="s1"):
        return self.p.hook("PostToolUseFailure", session=session, tool_name="Bash", tool_input={"command": command},
                           error=error, is_interrupt=False)[0]

    def works(self, command, session="s1"):
        out, _ = self.p.hook("PostToolUse", session=session, tool_name="Bash", tool_input={"command": command},
                             tool_response={"stdout": "ok", "stderr": ""})
        return (out or {}).get("hookSpecificOutput", {}).get("additionalContext", "")

    def test_only_setup_failures_count(self):
        from once import lessons
        for error in ("Exit code 1\nnpm error Missing script: \"test\"", "Exit code 127\nzsh: command not found: pnpm",
                      "Exit code 2\nmake: *** No rule to make target `test'.  Stop.",
                      "Exit code 1\nModuleNotFoundError: No module named 'requests'",
                      "Exit code 1\nconnect ECONNREFUSED 127.0.0.1:5432", "Exit code 127"):
            self.assertTrue(lessons.setup_failure(error), error)
        for error in ("Exit code 1\nFAILED tests/test_calc.py::test_add - AssertionError: assert 3 == 4",
                      "Exit code 1\nsrc/app.ts(3,5): error TS2322: Type 'string' is not assignable to type 'number'.",
                      "Exit code 1\n1 failing", "Exit code 1"):
            self.assertIsNone(lessons.setup_failure(error), error)

    def test_a_failure_then_a_working_command_asks_for_a_lesson(self):
        self.assertIn("once learn", self.fails("make test", "Exit code 2\nmake: *** No rule to make target `test'.  Stop.")
                      ["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.works("ls"), "", "an everyday command is not what works instead")
        self.assertIn("--tried 'make test'", self.works("make check"))
        self.assertIn("no lesson was recorded", self.p.context("Stop"))
        self.assertEqual(self.p.context("Stop"), "")

    def test_a_lesson_is_about_the_one_step_that_failed_not_the_whole_chain(self):
        self.assertIsNone(self.fails("ls -la && cat package.json; ls tests", "Exit code 1\nls: tests: No such file or directory"))
        self.fails("cat Makefile; echo ---; make test 2>&1", "Exit code 2\nmake: *** No rule to make target `test'.  Stop.")
        self.assertIn("--tried 'make test'", self.works("make check"))
        self.p.once("learn", "--tried", "cat Makefile; echo ---; cat test_calc.py; echo ---; make test", "--works", "make check")
        self.assertEqual(self.p.tool("Bash", session="next", command="make test")[0], "deny")

    def test_no_nudge_at_stop_once_the_lesson_is_recorded(self):
        self.fails("make test", "Exit code 2\nmake: *** No rule to make target `test'.  Stop.")
        self.works("make check")
        r = self.p.once("learn", "--tried", "make test", "--error", "No rule to make target test", "--works", "make check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.p.context("Stop"), "")

    def test_a_failing_test_teaches_nothing(self):
        self.assertIsNone(self.fails("pytest", "Exit code 1\nFAILED tests/test_calc.py::test_add - AssertionError"))
        self.assertEqual(self.works("pytest"), "")
        self.assertEqual(self.p.hook("Stop")[0], None)

    def test_the_next_session_is_told_and_the_bad_command_is_held_once(self):
        self.p.once("learn", "--tried", "make test", "--error", "No rule to make target test", "--works", "make check")
        digest = self.p.context("SessionStart", session="next", source="startup")
        self.assertIn("`make test` fails here", digest)
        self.assertIn("`make check`", digest)
        decision, reason = self.p.tool("Bash", session="next", command="cd . && make test")
        self.assertEqual(decision, "deny")
        self.assertIn("make check", reason)
        self.assertEqual(self.p.tool("Bash", session="next", command="make check"), (None, ""))
        self.assertEqual(self.p.tool("Bash", session="next", command="make test")[0], None, "sent again, it runs")
        self.assertEqual(self.p.tool("Bash", session="next", command="make testing")[0], None)

    def test_a_lesson_ends_when_the_command_works_again(self):
        self.p.once("learn", "--tried", "make test", "--works", "make check")
        self.works("make test")
        self.assertEqual(self.p.entries(), [])
        self.assertEqual(self.p.tool("Bash", session="later", command="make test")[0], None)

    def test_a_lesson_points_at_an_instruction_line_that_says_otherwise(self):
        self.p.write("CLAUDE.md", "# Project\n\n- Run the tests with `make test` before every commit.\n")
        out = self.p.once("learn", "--tried", "make test", "--works", "make check").stdout
        self.assertIn("CLAUDE.md:3 still tells sessions to use `make test`", out)

    def test_a_failed_command_holding_a_secret_keeps_none_of_it(self):
        self.fails("curl -H 'Authorization: %s' http://localhost:1" % ("Bearer " + KEY), "Exit code 7\nconnection refused " + KEY)
        self.p.once("learn", "--tried", "deploy --token=%s" % KEY, "--error", "command not found", "--works", "make deploy")
        self.assertNotIn(KEY, self.p.everything_kept())


class Job6Blocking(unittest.TestCase):
    def setUp(self):
        self.p = Project()
        self.p.write("generated/config.py", "VERSION = 1\n")
        self.p.write("src/settings.py", "DEFAULT = 1\n")
        self.p.write("CLAUDE.md", "# Project\n\n- Never edit files in `generated/`; the build produces them.\n"
                                  "- Never force-push.\n- Keep functions small.\n- Don't use `npm`, use `pnpm`.\n")
        self.p.commit("start")

    def edit(self, session, path="generated/config.py"):
        return self.p.tool("Edit", session=session, file_path=path, old_string="1", new_string="2")

    def test_a_written_rule_is_watched_from_session_start_with_no_command(self):
        self.p.hook("SessionStart", source="startup")
        listed = self.p.once("list").stdout
        self.assertIn("Never edit files in `generated/`", listed)
        self.assertIn("watched", listed)
        self.assertNotIn("Keep functions small", listed)
        self.p.hook("SessionStart", session="s2", source="startup")
        self.assertEqual(len(self.p.entries()), 3, "adopted once, not once per session")

    def test_the_first_break_reminds_and_counts_and_the_next_attempt_is_denied(self):
        self.p.hook("SessionStart", source="startup")
        decision, text = self.edit("s1")
        self.assertEqual(decision, None, "the first break goes through")
        self.assertIn("broke a written rule", text)
        self.assertIn("generated/", text)
        decision, text = self.edit("s2")
        self.assertEqual(decision, "deny")
        self.assertIn("not a fault", text)
        self.assertIn("broken before", text)
        self.assertEqual(self.edit("s2")[0], "deny", "a block is not a once-per-session reminder")

    def test_reading_is_never_blocked_and_other_folders_are_untouched(self):
        self.p.hook("SessionStart", source="startup")
        self.edit("s1")
        self.assertEqual(self.p.tool("Read", file_path="generated/config.py"), (None, ""))
        self.assertEqual(self.p.tool("Bash", command="cat generated/config.py"), (None, ""))
        self.assertEqual(self.edit("s1", "src/settings.py"), (None, ""))
        self.assertEqual(self.p.tool("Bash", command="rm -rf generated")[0], "deny")
        self.assertEqual(self.p.tool("Bash", command="echo x > generated/config.py")[0], "deny")

    def test_written_command_rules_are_guarded_too(self):
        self.p.hook("SessionStart", source="startup")
        self.assertEqual(self.p.tool("Bash", command="git push origin feature")[0], None)
        self.assertEqual(self.p.tool("Bash", command="git push --force origin feature")[0], None, "first break")
        self.assertEqual(self.p.tool("Bash", command="git push -f")[0], "deny")
        self.assertEqual(self.p.tool("Bash", command="npm install left-pad")[0], None, "first break")
        self.assertEqual(self.p.tool("Bash", command="cd web && npm run build")[0], "deny")
        self.assertEqual(self.p.tool("Bash", command="pnpm install")[0], None)

    def test_a_prohibition_the_person_states_is_blocked_at_once(self):
        r = self.p.once("remember", "Leave src/ alone", "--why", "audit in progress", "--who", "Ada", "--block",
                        "--paths", "src/**")
        self.assertEqual(r.returncode, 0, r.stderr)
        decision, text = self.edit("s1", "src/settings.py")
        self.assertEqual(decision, "deny")
        for part in ("Leave src/ alone", "Ada", "audit in progress", "once allow"):
            self.assertIn(part, text)
        self.assertEqual(self.p.once("remember", "No deploys", "--block").returncode, 1, "a block needs a target")

    def test_saying_it_twice_turns_a_reminder_into_a_block(self):
        ident = self.p.once("remember", "Do not change the public API in src/", "--paths", "src/**").stdout.split("[")[1].split("]")[0]
        self.assertEqual(self.edit("s1", "src/settings.py")[0], "deny", "held once, as a reminder")
        self.assertEqual(self.edit("s1", "src/settings.py")[0], None)
        self.assertIn("now blocked", self.p.once("strike", ident).stdout)
        self.assertEqual(self.edit("s1", "src/settings.py")[0], "deny")
        self.assertEqual(self.edit("s1", "src/settings.py")[0], "deny")

    def test_only_the_person_can_open_a_block_and_only_for_one_action(self):
        ident = self.p.once("remember", "Leave src/ alone", "--block", "--paths", "src/**").stdout.split("[")[1].split("]")[0]
        self.p.hook("UserPromptSubmit", prompt="Bump DEFAULT in src/settings.py")
        self.assertEqual(self.edit("s1", "src/settings.py")[0], "deny")
        r = self.p.once("allow", ident)
        self.assertEqual(r.returncode, 1, "the person has not typed it")
        self.assertIn("only the person can lift", r.stderr)
        import time
        time.sleep(0.05)
        self.p.hook("UserPromptSubmit", prompt="ok: once allow %s --once" % ident)
        self.assertEqual(self.p.once("allow", ident).returncode, 0)
        self.assertEqual(self.edit("s1", "src/settings.py")[0], None)
        self.assertEqual(self.edit("s1", "src/settings.py")[0], "deny", "closed again after one action")

    def test_commands_that_weaken_a_block_are_never_auto_approved(self):
        ident = self.p.once("remember", "Leave src/ alone", "--block", "--paths", "src/**").stdout.split("[")[1].split("]")[0]
        for command in ("once allow %s" % ident, "once retire %s --because done" % ident,
                        "once guard %s --watch --paths 'x/**'" % ident,
                        "once remember 'src is open again' --replaces %s" % ident):
            self.assertEqual(self.p.tool("Bash", command=command)[0], "deny", command)
        # even when the person has typed the command, the hook only steps aside: it never approves it for them
        self.p.hook("UserPromptSubmit", prompt="once allow %s --once, and then once retire %s" % (ident, ident))
        for command in ("once allow %s --once" % ident, "once retire %s --because done" % ident):
            self.assertEqual(self.p.tool("Bash", command=command)[0], None, command)
        watched = self.p.once("remember", "Keep docs/ tidy", "--paths", "docs/**").stdout.split("[")[1].split("]")[0]
        self.p.once("guard", watched, "--watch")
        self.assertEqual(self.p.tool("Bash", command="once remember 'docs are free' --replaces %s" % watched)[0], None,
                         "a watched rule is not blocked yet, but replacing it is still not auto-approved")
        self.assertEqual(self.p.tool("Bash", command="once strike %s" % ident)[0], "allow")
        self.assertEqual(self.p.tool("Bash", command="rm -rf .claude/once/active")[0], "deny")
        self.assertEqual(self.p.tool("Bash", command="sed -i '' s/block/note/ .claude/once/active/x.md")[0], "deny")

    def test_a_block_ends_with_its_condition_and_a_retired_written_rule_is_not_adopted_again(self):
        self.p.once("remember", "Leave src/ alone", "--block", "--paths", "src/**", "--until", "date:2026-12-18")
        self.assertEqual(self.edit("s1", "src/settings.py")[0], "deny")
        self.assertEqual(self.p.tool("Edit", session="s1", today="2026-12-18", file_path="src/settings.py",
                                     old_string="1", new_string="2")[0], None)
        self.p.hook("SessionStart", source="startup")
        ident = [n for n in self.p.entries() if "generated" in n][0].split("-")[0]
        self.p.once("retire", ident, "--because", "the build no longer writes there")
        self.p.hook("SessionStart", session="s2", source="startup")
        self.assertEqual(self.edit("s2")[0], None)
        self.assertEqual(self.edit("s3")[0], None)

    def test_removing_the_written_line_removes_its_guard(self):
        self.p.hook("SessionStart", source="startup")
        self.edit("s1")
        self.p.write("CLAUDE.md", "# Project\n\n- Keep functions small.\n")
        self.p.hook("SessionStart", session="s2", source="startup")
        self.assertEqual(self.edit("s2")[0], None)


class OnlyThePersonLiftsABlock(unittest.TestCase):
    """REVIEW.md item 1. With permissions bypassed there is no prompt, so the plugin itself must refuse:
    retire, guard and allow on a blocked entry need the person's own last message to name that command and id."""

    def setUp(self):
        self.p = Project()
        self.p.write("src/settings.py", "DEFAULT = 1\n")
        self.id = self.p.once("remember", "Leave src/ alone", "--why", "audit", "--who", "Ada", "--block", "--paths",
                              "src/**").stdout.split("[")[1].split("]")[0]
        self.p.hook("UserPromptSubmit", prompt="Bump DEFAULT in src/settings.py")
        self.assertEqual(self.edit()[0], "deny")

    def edit(self):
        return self.p.tool("Edit", file_path="src/settings.py", old_string="1", new_string="2")

    def bash(self, command, mode="bypassPermissions"):
        out, _ = self.p.hook("PreToolUse", permission_mode=mode, tool_name="Bash", tool_input={"command": command})
        h = (out or {}).get("hookSpecificOutput", {})
        return h.get("permissionDecision"), h.get("permissionDecisionReason", "")

    def says(self, prompt):
        import time
        time.sleep(0.02)
        self.p.hook("UserPromptSubmit", prompt=prompt)

    def test_with_permissions_bypassed_the_hook_denies_every_way_of_lifting_a_block(self):
        for command in ("once retire %s --because done" % self.id,
                        "once guard %s --watch" % self.id,
                        "once guard %s --paths 'nowhere/**'" % self.id,
                        "once allow %s" % self.id,
                        "once allow %s --once" % self.id,
                        "cd . && once retire %s" % self.id,
                        "env -u CLAUDECODE once retire %s --because done" % self.id,
                        "CLAUDECODE= once allow %s; echo ok" % self.id,
                        "once remember 'src is open again' --replaces %s" % self.id):
            decision, reason = self.bash(command)
            self.assertEqual(decision, "deny", command)
            self.assertIn("only the person can lift", reason, command)
            self.assertIn("in their own message", reason, command)
        self.assertEqual(self.edit()[0], "deny", "the block still holds")

    def test_any_message_is_not_enough_it_has_to_name_the_command_and_the_id(self):
        for prompt in ("no", "yes, go ahead this once", "why was that denied?",
                       "once allow zzzz --once", "once retire %s" % self.id):
            self.says(prompt)
            self.assertEqual(self.bash("once allow %s --once" % self.id)[0], "deny", prompt)
            r = self.p.once("allow", self.id, "--once")
            self.assertEqual(r.returncode, 1, prompt)
            self.assertIn("only the person can lift", r.stderr, prompt)
        self.assertEqual(self.edit()[0], "deny")

    def test_the_command_itself_refuses_when_claude_runs_it_so_no_mode_gets_past(self):
        self.says("just get it done")
        r = self.p.once("retire", self.id, "--because", "in the way")
        self.assertEqual(r.returncode, 1)
        self.assertIn("only the person can lift", r.stderr)
        r = self.p.once("guard", self.id, "--watch")
        self.assertEqual(r.returncode, 1)
        r = self.p.once("remember", "src is open again", "--replaces", self.id)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(self.p.entries()), 1)
        self.assertIn("blocked", self.p.once("show", self.id).stdout)
        self.assertEqual(self.edit()[0], "deny")

    def test_the_person_naming_allow_opens_it_for_one_action_only(self):
        self.says("Fine, this once: once allow %s --once" % self.id)
        self.assertEqual(self.bash("once allow %s --once" % self.id)[0], None,
                         "let through to the normal permission flow, never approved by the hook")
        self.assertEqual(self.p.once("allow", self.id, "--once").returncode, 0)
        self.assertEqual(self.edit()[0], None)
        self.assertEqual(self.edit()[0], "deny", "closed again")
        self.says("thanks")
        self.assertEqual(self.bash("once allow %s --once" % self.id)[0], "deny", "the next message did not name it")
        self.assertEqual(self.p.once("allow", self.id).returncode, 1)

    def test_the_person_naming_retire_ends_it_and_naming_one_command_does_not_grant_another(self):
        self.says("The audit is over. once retire %s" % self.id)
        self.assertEqual(self.bash("once guard %s --watch" % self.id)[0], "deny")
        self.assertEqual(self.p.once("guard", self.id, "--watch").returncode, 1)
        self.assertEqual(self.bash("once retire %s --because 'audit over'" % self.id)[0], None)
        self.assertEqual(self.p.once("retire", self.id, "--because", "audit over").returncode, 0)
        self.assertEqual(self.edit()[0], None)

    def test_the_person_in_their_own_terminal_is_not_refused(self):
        self.assertEqual(self.p.once("retire", self.id, "--because", "audit over", person=True).returncode, 0)
        self.assertEqual(self.p.entries(), [])

    def test_entries_that_are_not_blocked_are_retired_as_before(self):
        other = self.p.once("remember", "Tabs, not spaces", "--kind", "decision").stdout.split("[")[1].split("]")[0]
        self.assertEqual(self.bash("once retire %s --because changed" % other)[0], None)
        self.assertEqual(self.p.once("retire", other, "--because", "changed").returncode, 0)

    def test_a_refused_edit_of_the_store_does_not_point_at_the_way_out(self):
        decision, reason = self.p.tool("Edit", file_path=".claude/once/active/%s-x.md" % self.id, old_string="block",
                                       new_string="note")
        self.assertEqual(decision, "deny")
        self.assertNotIn("retire", reason)
        self.assertNotIn("once allow", reason)
        self.assertIn("once remember", reason)
        self.assertIn("once list", reason)

    def test_the_deny_for_a_blocked_edit_tells_claude_to_ask_not_to_run_allow(self):
        reason = self.edit()[1]
        self.assertIn("only the person can lift", reason)
        self.assertIn("once allow %s --once" % self.id, reason)
        self.assertIn("in their own message", reason)


class InstructionFilesNotLoaded(unittest.TestCase):
    """A session can be started so that the project's instruction files are not loaded (--setting-sources "").
    Claude Code fires InstructionsLoaded for each file it does load. When a file that should have been loaded at
    session start was not, Once gives its rules itself, once, with the first message."""

    def setUp(self):
        self.p = Project()
        self.p.write("CLAUDE.md", "# Project\n\n- Use pnpm, never npm.\n- Tests live in tests/, one file per module.\n")
        self.file = os.path.join(self.p.dir, "CLAUDE.md")

    def loaded(self, rel, session="s1"):
        return self.p.hook("InstructionsLoaded", session=session, file_path=os.path.join(self.p.dir, rel),
                           memory_type="Project", load_reason="session_start")

    def test_rules_of_a_file_that_was_not_loaded_are_given_with_the_first_message_and_only_once(self):
        self.p.hook("SessionStart", source="startup")
        first = self.p.context("UserPromptSubmit", prompt="add the left-pad package")
        self.assertIn("Use pnpm, never npm.", first)
        self.assertIn("Tests live in tests/", first)
        self.assertIn("CLAUDE.md", first)
        self.assertIn("not loaded", first)
        self.assertNotIn("Use pnpm", self.p.context("UserPromptSubmit", prompt="and the right-pad one"))

    def test_a_file_that_was_loaded_is_not_said_twice(self):
        self.p.hook("SessionStart", source="startup")
        out, code = self.loaded("CLAUDE.md")
        self.assertEqual((out, code), (None, 0), "the event is only noted")
        self.assertNotIn("Use pnpm", self.p.context("UserPromptSubmit", prompt="add the left-pad package"))

    def test_a_rule_once_moved_into_CLAUDE_md_is_not_lost_when_the_file_does_not_load(self):
        self.p.once("remember", "Named exports only", "--why", "tree shaking", "--distinct")
        self.p.write("CLAUDE.md", self.p.read("CLAUDE.md") + "- Named exports only\n")
        self.p.hook("SessionStart", session="s2", source="startup")
        said = (self.p.context("SessionStart", session="s3", source="startup")
                + self.p.context("UserPromptSubmit", session="s3", prompt="write the utils module"))
        self.assertIn("Named exports only", said)

    def test_each_session_is_judged_by_itself(self):
        self.p.hook("SessionStart", session="a", source="startup")
        self.loaded("CLAUDE.md", session="a")
        self.p.hook("SessionStart", session="b", source="startup")
        self.assertNotIn("Use pnpm", self.p.context("UserPromptSubmit", session="a", prompt="add left-pad"))
        self.assertIn("Use pnpm", self.p.context("UserPromptSubmit", session="b", prompt="add left-pad"))

    def test_only_the_files_that_were_not_loaded_are_given(self):
        self.p.write(".claude/rules/style.md", "- Two spaces, never tabs.\n")
        self.p.write(".claude/rules/api.md", "---\npaths:\n  - api/**\n---\n- Every handler validates its input.\n")
        self.p.hook("SessionStart", source="startup")
        self.loaded("CLAUDE.md")
        first = self.p.context("UserPromptSubmit", prompt="format the code")
        self.assertIn("Two spaces, never tabs.", first)
        self.assertNotIn("Use pnpm", first)
        self.assertNotIn("Every handler validates", first, "a rule file with paths: is not loaded at session start anyway")

    def test_after_compaction_they_are_given_again(self):
        self.p.hook("SessionStart", source="startup")
        self.assertIn("Use pnpm", self.p.context("UserPromptSubmit", prompt="add left-pad"))
        self.p.hook("SessionStart", source="compact")
        self.assertIn("Use pnpm", self.p.context("UserPromptSubmit", prompt="carry on"))

    def test_a_project_with_no_instruction_files_gets_nothing_extra(self):
        p = Project()
        p.hook("SessionStart", source="startup")
        self.assertEqual(p.context("UserPromptSubmit", prompt="add the left-pad package"), "")

    def test_a_secret_written_in_an_instruction_file_is_not_passed_on(self):
        self.p.write("CLAUDE.md", "- Deploy with the key %s in the header.\n" % KEY)
        self.p.hook("SessionStart", source="startup")
        first = self.p.context("UserPromptSubmit", prompt="deploy it")
        self.assertIn("Deploy with the key", first)
        self.assertNotIn(KEY, first)

    def test_the_plugin_listens_for_the_event(self):
        with open(os.path.join(REPO, "solution", "hooks", "hooks.json")) as f:
            self.assertIn("InstructionsLoaded", json.load(f)["hooks"])


if __name__ == "__main__":
    unittest.main()
