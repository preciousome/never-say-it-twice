# Two commits, then rules still arrive when CLAUDE.md is not loaded

**Their words:**

> go ahead with all

**What I did:**

- I made the two commits they had been asked about, without pushing and without an attribution line: `1774c2f` (only the person lifts a block) and `0dfc718` (say so when python3 is missing or too old, with the work-log entries since the last commit). The README and the test file held changes for both, so I split those by hunk.
- I then did the fix for instruction files that are not loaded, tests first: nine tests in a new class `InstructionFilesNotLoaded`; seven failed and two passed before I touched the plugin (the two describe behaviour that must stay).
- I added an `InstructionsLoaded` hook that notes each instruction file Claude Code loads. With the first message of a session, Once gives the rules of the files that should have been loaded at session start and were not, once, scrubbed of secrets; again after compaction. A file that was loaded is not repeated.
- I checked it with real Claude: the scratch project that answered UNKNOWN under `--setting-sources ""` now answers with the rule when the plugin is on.
- I changed `scenarios/run.py` to launch sessions with the organisers' flags (`--setting-sources "" --strict-mcp-config`), with `ONCE_SETTING_SOURCES` to switch back, and ran all eight scenarios (Haiku, one run each): all pass with the plugin, and the seven with a "without" arm fail without it.
- I added to the README: sharing with a teammate, what happens when instruction files are not loaded, the new test count, and the launch flags used.
- I ran `make test` (88 pass) and `./check` (no FAIL, one WARN: the path in an earlier work-log entry).
- I did not commit this third piece of work, and did not push.

**Files changed:**

- solution/hooks/hooks.json
- solution/lib/once/hooks.py
- solution/lib/once/store.py
- scenarios/run.py
- tests/test_once.py
- README.md

**Where it stands:** waiting for them. The two commits are made. The fix and the README lines are done and uncommitted until they say "commit".
