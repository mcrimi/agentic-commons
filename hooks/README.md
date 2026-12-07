# Hooks for agentic-commons

These hooks wire `agentic-commons` into **Claude Code** with zero silent uploads:

| Hook | Event | What it does |
|---|---|---|
| `hooks/session-start.sh` | `SessionStart` | Injects `commons context --cwd <repo>` (scoped to current git repo + global `*`) |
| `hooks/prompt-recall.sh` | `UserPromptSubmit` | Runs noise-gated `commons recall` (prints nothing on unrelated prompts) |
| `hooks/stop-nudge.sh` | `Stop` | Lightweight wrap-up reminder when dirty git changes exist; strictly opt-in, never writes |

## Automatic Setup (Claude Code)

From your local checkout of your team's `agentic-commons` repo:

```sh
./install.sh --hooks
```

That symlinks the 4 skills into `~/.claude/skills/` and idempotently merges the hooks into `~/.claude/settings.json`.

## Manual `~/.claude/settings.json` Snippet

Replace `/PATH/TO/agentic-commons` with your local clone path:

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "/PATH/TO/agentic-commons/hooks/session-start.sh"
          }
        ]
      }
    ],
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "/PATH/TO/agentic-commons/hooks/prompt-recall.sh"
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "/PATH/TO/agentic-commons/hooks/stop-nudge.sh"
          }
        ]
      }
    ]
  }
}
```

## Other Harnesses (Codex, Gemini CLI, Cursor)

Because the core CLI is plain Python stdlib, any agent that can run shell commands can use `agentic-commons` without hooks:

- Add a 3-line pointer in your user/global instructions telling the agent to run `/PATH/TO/agentic-commons/commons context --cwd "$(pwd)"` at the start of non-trivial tasks and `commons search <words>` when unsure about team conventions or past decisions.
