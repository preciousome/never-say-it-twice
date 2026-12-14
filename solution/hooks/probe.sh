#!/bin/sh
# Throwaway probe shim (Step 1). No python3, or any error, means exit 0 with no output.
command -v python3 >/dev/null 2>&1 || exit 0
python3 "$(dirname "$0")/probe.py" "$1" 2>/dev/null
exit 0
