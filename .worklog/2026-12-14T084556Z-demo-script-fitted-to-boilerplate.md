- **Their words:**

  > so can you review and possibly edit the script to hold the best prompts and content that suits the project

- **What I did:** I cloned the public boilerplate into my scratchpad and read its main files. I dry-ran the demo's fixed steps there with the plugin's `once` command and its hooks, called by hand (no real Claude session). That showed part 3 of the old script would fail: `git branch v2` makes an empty branch, the merge says "Already up to date", and the rule never ends. I rewrote docs/DEMO.md for the boilerplate: a clone step, a `v2` branch with its own commit, a Gin-versus-gorilla/mux decision in part 2, `internal/ws/` for the temporary rule, the migrations folder for the blocked rule, and matching commands in part 5. In the dry run the new setup ended the rule after the merge and denied an edit to a migration. I did not run the new prompts in a real Claude session.
- **Files changed:** docs/DEMO.md
- **Where it stands:** done, uncommitted. The script still needs one rehearsal in real sessions by them, since Claude's wording varies.
