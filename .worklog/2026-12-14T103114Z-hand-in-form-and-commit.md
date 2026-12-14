# Hand-in form text, video link, and committing the rest

**Their words:**

> [pasted: a git error saying local changes to infrastructure/router/mux-router.go would be overwritten by merge, and that the merge with strategy ort failed, about 3 lines]

> dont merge it

> give me a command to do it

> if there is not change to merge make a small change so i can merge it for demo purposes with the command you will also give me

> add some postgress migrations

> for the never say it twice challenge give me content for all these fields
>
> [pasted: the hand-in form's fields and questions for "Never say it twice", about 40 lines]

> can you please look through everything and commit what needs to be committed the link to the video is
>
> https://youtu.be/nxETfrL_zh4

**What I did:**

- This session started in their Go boilerplate, the demo project, not in this repo. There I explained why `git merge v2` was refused (a staged deletion), did not merge, and gave them a command to run; they ran the merge themselves. I added three Postgres migrations and fixed the Makefile's migrations path, tested them on a throwaway Postgres in my scratch folder, and committed nothing there.
- For the hand-in form I read this repo's README, `./check`, the plugin's code and `docs/DEMO.md`, ran `./check` (no FAIL, 2 WARN) and the 88 tests (all pass), and checked that the plugin imports nothing that reaches the network and runs only local `git`. I wrote text for each field.
- Here: they asked me to look through everything, so I read the uncommitted work-log entries; I changed none of them. I added the demo video link near the top of `README.md`. I committed `docs/DEMO.md` with `README.md`, then the work-log entries since the last commit, this one included. No attribution line, no push.
- I left `.claude/once/` uncommitted, and did not redact the home-folder path in `2026-12-14T060335Z-step-1-probe.md`: only they may change an earlier entry.

**Files changed:**

- README.md
- .worklog/2026-12-14T103114Z-hand-in-form-and-commit.md (this entry)
- Committed without changes: docs/DEMO.md and the earlier uncommitted work-log entries

**Where it stands:** committed, not pushed. Waiting for them: to push, to redact the path in that one entry by hand if they want, and to paste the form text.
