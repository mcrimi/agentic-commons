#!/usr/bin/env sh
# Install agentic-commons skills (and optionally Claude Code hooks).
set -eu

REPO_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SKILLS_DIR="${HOME}/.claude/skills"
SETTINGS_FILE="${HOME}/.claude/settings.json"
INSTALL_HOOKS=0
DRY_RUN=0

usage() {
  cat <<EOF
Usage: ./install.sh [OPTIONS]

Options:
  --skills-dir DIR   Target directory for skill symlinks (default: ~/.claude/skills)
  --hooks            Also wire Claude Code hooks into settings.json (idempotent)
  --settings FILE    Path to Claude Code settings.json (default: ~/.claude/settings.json)
  --dry-run          Print actions without changing anything
  -h, --help         Show this help
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --skills-dir)
      SKILLS_DIR="$2"
      shift 2
      ;;
    --hooks)
      INSTALL_HOOKS=1
      shift
      ;;
    --settings)
      SETTINGS_FILE="$2"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      printf 'Unknown option: %s\n' "$1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

SKILLS="agentic-commons memorize capture-decision save-plan"

if [ "$DRY_RUN" -eq 0 ]; then
  mkdir -p "$SKILLS_DIR"
fi

for skill in $SKILLS; do
  SRC="$REPO_ROOT/skills/$skill"
  DEST="$SKILLS_DIR/$skill"
  if [ ! -d "$SRC" ]; then
    printf 'error: missing skill directory %s\n' "$SRC" >&2
    exit 1
  fi
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run] ln -sfn %s %s\n' "$SRC" "$DEST"
  else
    ln -sfn "$SRC" "$DEST"
    printf 'Linked skill %s -> %s\n' "$skill" "$DEST"
  fi
done

if [ "$INSTALL_HOOKS" -eq 1 ]; then
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '[dry-run] merge hooks into %s\n' "$SETTINGS_FILE"
  else
    python3 -c '
import json, os, sys
from pathlib import Path

repo_root = Path(sys.argv[1]).resolve()
settings_path = Path(sys.argv[2]).expanduser()
settings_path.parent.mkdir(parents=True, exist_ok=True)

data = {}
if settings_path.is_file():
    raw = settings_path.read_text(encoding="utf-8").strip()
    if raw:
        data = json.loads(raw)

hooks = data.setdefault("hooks", {})
desired = {
    "SessionStart": str(repo_root / "hooks" / "session-start.sh"),
    "UserPromptSubmit": str(repo_root / "hooks" / "prompt-recall.sh"),
    "Stop": str(repo_root / "hooks" / "stop-nudge.sh"),
}

for event, cmd in desired.items():
    entries = hooks.setdefault(event, [])
    already = False
    for entry in entries:
        for h in entry.get("hooks", []):
            if h.get("command") == cmd:
                already = True
    if not already:
        entries.append({"hooks": [{"type": "command", "command": cmd}]})

settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(f"Configured Claude Code hooks in {settings_path}")
' "$REPO_ROOT" "$SETTINGS_FILE"
  fi
fi
