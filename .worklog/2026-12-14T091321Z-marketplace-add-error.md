- **Their words:**

  > [pasted: an error from Claude Code's "Marketplace source" prompt, saying 'preciousome/never-say-it-twice /plugin install once@never-say-it-twice' is not a valid GitHub owner/repo shorthand, about 9 lines]

- **What I did:** I read the error: both install lines had gone into the marketplace source field as one value. I checked the git remote and the public GitHub API and found that the repo on GitHub exists but has no branches yet, so the install from GitHub cannot work until they push. I told them to enter the lines one at a time, and to use `./try-plugin` until the repo is pushed. I did not push anything.
- **Files changed:** none (only this log entry).
- **Where it stands:** waiting for them: either they push the repo themselves, or they use `./try-plugin` for the demo.
