- **Their words:**

  > [pasted: terminal output of `/plugin marketplace add preciousome/never-say-it-twice`, ending in "Error: Marketplace file not found at [removed]/.claude-plugin/marketplace.json", about 5 lines]

- **What I did:** I checked the public GitHub API again: the repo still has no branches, so the clone Claude Code made was empty and held no marketplace file. I checked that the failed add left no folder behind. I told them the error is the empty repo, that they need to push `main` themselves, and that `./try-plugin` works meanwhile. I did not push.
- **Files changed:** none (only this log entry).
- **Where it stands:** waiting for them to push the repo, or to use `./try-plugin`.
