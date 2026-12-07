#!/usr/bin/env sh
# Claude Code UserPromptSubmit hook: noise-gated repo-scoped recall (silent on unrelated prompts).
set -eu

HOOK_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
REPO_ROOT=$(CDPATH= cd -- "$HOOK_DIR/.." && pwd)
STORE="${COMMONS_ROOT:-$REPO_ROOT}"

[ -f "$REPO_ROOT/commons.py" ] || exit 0

exec python3 -c '
import json, os, subprocess, sys

repo_root, store = sys.argv[1], sys.argv[2]
raw = sys.stdin.read().strip()
if not raw:
    sys.exit(0)

prompt = ""
cwd = os.getcwd()
try:
    data = json.loads(raw)
    if isinstance(data, dict):
        prompt = str(data.get("prompt") or data.get("user_prompt") or "").strip()
        if data.get("cwd"):
            cwd = str(data["cwd"])
except Exception:
    prompt = raw

if not prompt or prompt.startswith("/"):
    sys.exit(0)

subprocess.run(
    [sys.executable, os.path.join(repo_root, "commons.py"), "--root", store, "recall", "--cwd", cwd, "--", prompt],
    check=False,
)
' "$REPO_ROOT" "$STORE" 2>/dev/null || true
