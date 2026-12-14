#!/bin/sh
# Runs one Once hook. It must never break a session: whatever goes wrong, exit 0.
# Once needs python3 (3.8 or newer, standard library only). If that is missing, it says so once, at session
# start, and stays out of the way for the rest of the session.

off() {
  if [ "$1" = SessionStart ]; then
    m="Once is off in this session: $2. Nothing is remembered, brought back or blocked until that is fixed. The session itself is not affected."
    printf '{"systemMessage":"%s","hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"[once] %s"}}\n' "$m" "$m"
  fi
  exit 0
}

py=$(command -v python3 2>/dev/null) || off "$1" "it needs python3 on PATH and found none"
# On macOS without the developer tools, /usr/bin/python3 is a stand-in that opens an install dialog. Do not run it.
if [ "$py" = /usr/bin/python3 ] && [ -x /usr/bin/xcode-select ] && ! /usr/bin/xcode-select -p >/dev/null 2>&1; then
  off "$1" "it needs python3, and this Mac has only the stand-in that asks to install the developer tools"
fi
if [ "$1" = SessionStart ]; then
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1 \
    || off "$1" "it needs python3 version 3.8 or newer, and the python3 on PATH is older or does not run"
fi
python3 "${0%/*}/../bin/once" hook "$1" 2>/dev/null
exit 0
