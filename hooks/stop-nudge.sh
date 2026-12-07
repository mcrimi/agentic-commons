#!/usr/bin/env sh
# Claude Code Stop hook: lightweight opt-in wrap-up nudge (never uploads or writes silently).
set -eu

WORK_CWD=$(python3 -c '
import json, os, sys
raw = sys.stdin.read().strip()
cwd = os.getcwd()
if raw:
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            # Avoid infinite reminder loops if Claude Code signals stop_hook_active
            if data.get("stop_hook_active"):
                sys.exit(2)
            if data.get("cwd"):
                cwd = str(data["cwd"])
    except Exception:
        pass
print(cwd)
') || exit 0

# Only nudge when working inside a git repo that has dirty changes
if git -C "$WORK_CWD" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  if [ -n "$(git -C "$WORK_CWD" status --porcelain 2>/dev/null)" ]; then
    printf '%s\n' "[agentic-commons] If this session uncovered a reusable gotcha, architectural decision, or active plan worth sharing with the team, offer to capture it with /memorize, /capture-decision, or /save-plan (opt-in only)."
  fi
fi
exit 0
