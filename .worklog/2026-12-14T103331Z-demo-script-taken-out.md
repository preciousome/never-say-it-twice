# Why the work log is handed in, and the demo script taken out

**Their words:**

> why do i need to upload my own work entries

> and is there any need to commit the demo it was for my personal video

> please remove it

**What I did:**

- I read the challenge brief in the repo's first commit. Its submission checklist lists the work log, kept by Claude, as one of the items to hand in. I told them that, and that `./check` only warns when entries are not committed.
- I told them `docs/DEMO.md` is not required: the checklist asks for a video link, not a script.
- At their request I took it out before anything was pushed. I moved `main` back to `ee82fdd`, keeping every file on disk, and made the commits again without `docs/DEMO.md`: one for the README video link, one for the work log. My previous entry says `docs/DEMO.md` was committed; that commit was replaced before any push and never reached GitHub.
- The file is still on their disk. I listed it in `.git/info/exclude`, git's local ignore list, which is never committed.
- No push.

**Files changed:**

- .git/info/exclude (local only, not committed)
- .worklog/2026-12-14T103331Z-demo-script-taken-out.md (this entry)
- docs/DEMO.md is no longer committed; the file itself is unchanged

**Where it stands:** committed, not pushed. Waiting for them: to push, and to redact the path in `2026-12-14T060335Z-step-1-probe.md` by hand if they want.
