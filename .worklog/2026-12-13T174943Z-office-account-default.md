**Their words:**

can i just close the app and open again?
it should be the default for vscodium

**What I did:**

They want the office account as the default for all of VSCodium, not only in a separate profile. A restart alone would not have done that, because the default profile had no office setting. I added `claudeCode.environmentVariables` with `CLAUDE_CONFIG_DIR` pointing at the office config folder to VSCodium's default user settings. I checked that the file still parses and the path keeps its trailing space. I left the separate office profile from earlier in place; it is now redundant, and I told them they can delete it.

**Files changed:**

- VSCodium default user settings file, outside this repo (path [removed])
- .worklog/2026-12-13T174943Z-office-account-default.md

**Where it stands:**

Waiting for them. They need to quit and reopen VSCodium, then run /status in a new chat. I have not yet seen a chat start on the office account.
