# Push pointed at the kit repo

**Their words:**

> i am trying to push and it seems its still pointing to the original proxify repo instead of my personal one

**What I did:**

- I looked at the git config. Both remotes were right (`origin` is their repo, `kit` is the starter), but the `main` branch still followed `kit`, because renaming the remote in the setup step carried the branch's tracking along with it. A plain `git push` therefore went to the kit.
- My first fix command also held a `git push --dry-run` to check the target. The repo's deny rule for `git push` refused the whole command, so nothing ran. That was my mistake: the rule here is never to push, and a dry run is still a push command. I ran the fix again without it.
- I changed one local setting, `branch.main.remote`, from `kit` to `origin`. I did not push and did not commit.
- They told me they were trying to push; I don't know whether any push went through.

**Files changed:** none in the repo (`.git/config` only).

**Where it stands:** waiting for them. A plain `git push` should now go to their repo; I have not checked that by pushing. The work on "only the person lifts a block" is still uncommitted, so a push now would not include it.
