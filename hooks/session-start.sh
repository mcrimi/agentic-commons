#!/usr/bin/env sh
# Claude Code SessionStart hook: injects a token-budgeted, repo-scoped commons brief.
set -eu

HOOK_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
REPO_ROOT=$(CDPATH= cd -- "$HOOK_DIR/.." && pwd)
STORE="${COMMONS_ROOT:-$REPO_ROOT}"

[ -f "$REPO_ROOT/commons.py" ] || exit 0

WORK_CWD=$(python3 -c '
import json, os, sys
raw = sys.stdin.read().strip()
cwd = os.getcwd()
if raw:
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and data.get("cwd"):
            cwd = str(data["cwd"])
    except Exception:
        pass
print(cwd)
')

exec python3 "$REPO_ROOT/commons.py" --root "$STORE" context --cwd "$WORK_CWD" 2>/dev/null || true
