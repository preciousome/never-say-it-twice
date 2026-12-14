# Only the person lifts a block

**Their words:**

> Read REVIEW.md at the top of the repo. It's a review I had done in another session, and git ignores it. Do item 1 of its status section: only I can lift a block, even with permissions bypassed. Write the tests first and show me them failing, then make them pass, then run make test and ./check. Don't commit until I say.

**What I did:**

- I read REVIEW.md and did item 1 of its status section only.
- I wrote the tests first: a new class `OnlyThePersonLiftsABlock` with nine tests, and the test helper now runs the CLI with `CLAUDECODE=1`, as Claude's shell does. I ran them before touching the plugin: seven failed, two passed (those two check behaviour that must stay the same).
- I then changed the plugin. The UserPromptSubmit hook records the `once retire|guard|allow <id>` commands the person typed in their last message. A new first PreToolUse step denies those commands, and `remember --replaces`, on a blocked entry unless the last message names that command and id; it also denies them when wrapped in another command. The CLI refuses the same way when Claude runs it. `once allow` no longer opens on "any message since the deny".
- I changed the deny texts: the store's deny names only `once remember` and `once list`; a blocked edit says only the person can lift it by typing `once allow <id> --once` in their own message.
- I changed two older tests that encoded the old behaviour, and the wording in SKILL.md, README.md and docs/PLAN.md.
- I ran `make test`: 78 tests, all pass. I ran `./check`: no FAIL, the same one WARN as before (an earlier work-log entry holds a path).
- I did not run any scenario with Claude, and did not run a real session with permissions bypassed. I did not commit.

**Files changed:**

- solution/lib/once/guard.py
- solution/lib/once/hooks.py
- solution/lib/once/cli.py
- solution/skills/memory/SKILL.md
- tests/test_once.py
- README.md
- docs/PLAN.md

**Where it stands:** waiting for them. The work is done and uncommitted; they said not to commit until they say.
