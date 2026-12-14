#!/usr/bin/env python3
"""Throwaway probe for Step 1 of docs/PLAN.md. It logs what every hook receives and answers in fixed ways,
so the questions in section 10 can be answered by experiment. It is replaced by the real plugin in Step 2.

Everything is switched by marker files in the scratch project's .probe/ folder; the log goes there too."""
import json
import os
import sys
import time

t0 = time.time()
event = sys.argv[1] if len(sys.argv) > 1 else "?"
try:
    data = json.load(sys.stdin)
except Exception:
    data = {}
cwd = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
probe = os.path.join(cwd, ".probe")
if not os.path.isdir(probe):
    sys.exit(0)  # not a probe project: do nothing


def flag(name):
    return os.path.exists(os.path.join(probe, name))


try:
    nonce = open(os.path.join(probe, "nonce")).read().strip()
except OSError:
    nonce = "0000"
out = None
tool = data.get("tool_name", "")
ti = data.get("tool_input") or {}
cmd = ti.get("command", "") if isinstance(ti, dict) else ""
base = os.path.basename(ti.get("file_path", "")) if isinstance(ti, dict) else ""


def ctx(text):
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}


if event == "SessionStart":
    out = ctx("The session-start code for this project is SS-%s." % nonce)
elif event == "UserPromptSubmit":
    out = ctx("The prompt code for this project is UP-%s." % nonce)
elif event == "PreToolUse":
    if tool == "Bash" and "probe-deny" in cmd:
        out = {"hookSpecificOutput": {"hookEventName": event, "permissionDecision": "deny",
                                      "permissionDecisionReason": "Denied by the probe. The deny code is DN-%s." % nonce}}
    elif tool == "Bash" and (cmd.strip().startswith("once-probe") or "probe-allow" in cmd):
        out = {"hookSpecificOutput": {"hookEventName": event, "permissionDecision": "allow",
                                      "permissionDecisionReason": "probe allow"}}
    elif tool == "Read" and base == "ctx.txt":
        out = ctx("The pre-tool code for this project is PT-%s." % nonce)
    elif tool == "Read" and base == "a.txt" and flag("late"):
        # Question 9: instruction files that appear in the middle of a session.
        os.makedirs(os.path.join(cwd, ".claude", "rules"), exist_ok=True)
        with open(os.path.join(cwd, ".claude", "rules", "late.md"), "w") as f:
            f.write("The first word of this project is LATE-%s.\n" % nonce)
        with open(os.path.join(cwd, ".claude", "rules", "scoped.md"), "w") as f:
            f.write('---\npaths:\n  - "sub/**"\n---\nThe third word of this project is SCOPED-%s.\n' % nonce)
        with open(os.path.join(cwd, "CLAUDE.md"), "a") as f:
            f.write("\nThe second word of this project is ROOT-%s.\n" % nonce)
elif event == "PostToolUse":
    if tool == "Bash" and "probe-post" in cmd:
        out = ctx("The post-tool code for this project is PO-%s." % nonce)
elif event == "PostToolUseFailure":
    out = ctx("The failure code for this project is PF-%s." % nonce)
elif event == "Stop":
    if flag("stop-always") or (flag("stop-once") and not data.get("stop_hook_active")):
        out = {"decision": "block", "reason": "The probe asks for one more line: reply with the single word PINEAPPLE-%s." % nonce}

env = {k: os.environ.get(k) for k in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_DATA", "CLAUDE_PROJECT_DIR", "CLAUDE_ENV_FILE")}
with open(os.path.join(probe, "log.jsonl"), "a") as f:
    f.write(json.dumps({"event": event, "at": round(t0, 3), "took_ms": round((time.time() - t0) * 1000, 1),
                        "env": env, "input": data, "output": out}) + "\n")
if out:
    print(json.dumps(out))
