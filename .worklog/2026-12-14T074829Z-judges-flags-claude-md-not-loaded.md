# The judges' launch flags: CLAUDE.md is not loaded

**Their words:**

> [pasted: a group-chat question on using an isolated profile, with the organisers' replies: the final round runs on their account with a clean setup, and the launch flags `--setting-sources ""`, `--strict-mcp-config` and `--plugin-dir`, about 30 lines]

**What I did:**

- I read the replies. They close the account question: building on any account is fine, and final checks should run in a clean setup.
- I tested the flag by experiment in a scratch project outside the repo: with `--setting-sources ""` Claude did not know a rule written in the project's CLAUDE.md; with `--setting-sources project,local` it did.
- I ran a second probe with a throwaway plugin in my scratch folder: an `InstructionsLoaded` hook fires at session start when an instruction file is loaded, and does not fire under `--setting-sources ""`.
- I told them what this breaks in Once (a rule moved into CLAUDE.md is left out of the session digest, so under that flag it is lost) and what I recommend. I did not change the plugin.
- I changed no files in the repo, and did not commit or push.

**Files changed:** none.

**Where it stands:** waiting for them: to say whether I should make that fix, and for "commit" on the two uncommitted pieces of work.
