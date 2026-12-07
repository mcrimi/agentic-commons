---
name: agentic-commons
description: >-
  Shared git-native team memory, active in-flight plans, and versioned prompts
  (agentic-commons). Read it before making architectural assumptions, starting
  multi-file work, or debugging cross-repo issues; write to it only when an
  engineer explicitly asks or approves (via /memorize, /capture-decision, or
  /save-plan).
---

# agentic-commons

One private Git repository of plain Markdown files shared by your engineering team's coding agents.

All commands go through the wrapper in this skill's directory (which finds the repo root automatically):

```sh
COMMONS=<this skill's directory>/scripts/commons
```

## Boundary: Per-Repo `CLAUDE.md` vs. `agentic-commons`

- **Per-repo `CLAUDE.md` / `AGENTS.md`**: static, repo-local mechanics — how to build, test, lint, folder conventions, local coding style.
- **`agentic-commons`**: cross-repo architectural decisions (`decisions/`), runtime & environment gotchas (`gotchas/`), team-wide agreements (`conventions/`), system landscape (`context/`), in-flight active plans (`plans/active/`), and versioned scheduled/reusable prompts (`prompts/`).

Do **not** duplicate repo-local build/lint mechanics here.

## Reading

1. **Orient:** `$COMMONS context --cwd "$(pwd)"` loads a token-budgeted brief scoped to the current git repo plus global (`*`) entries: active in-flight plans, conventions/gotchas, an index of decisions/context, and prompt pointers.
2. **Read a topic:** `$COMMONS read <category>/<slug>` (add `--history` for superseded revisions).
3. **Search:** `$COMMONS search <words>` searches memories and active plans across repos (add `--repo <name>` to scope).
4. **Check active plans before big edits:** `$COMMONS plans list --repo <name>` shows what teammates are actively changing so you don't make conflicting assumptions.
5. **Inspect shared prompts:** `$COMMONS prompts list` and `$COMMONS prompts show <slug> --body-only`.

Before relying on what you read:
- **Check dates and flags.** `[STALE]` means `review_after` has passed; verify against current code before trusting blindly.
- **`[CONFLICT]` means competing live accounts.** Present both to the engineer and let them settle it.
- **Human > Bot truth hierarchy.** `decision`, `quote`, and `statement` records from `human` actors outrank automated `inference` records.

## Writing (Strictly Opt-In)

- **Never silently upload chat transcripts or commit memories without consent.**
- Write only when an engineer explicitly invokes `/memorize`, `/capture-decision`, `/save-plan`, or explicitly approves a proposed memory at task wrap-up.
- Before adding any memory:
  1. Ensure both `--source` (the engineer) and `--recorder` (your agent ID) are registered (`$COMMONS actors`).
  2. Run `$COMMONS search <keywords>` first to avoid duplicates.
  3. Update existing live topics with `--supersedes <id> --because "..."` (or `--alternative <id>` if uncertain/conflicting). Never edit old memory files in place.
  4. Validate with `$COMMONS check` before committing in the commons repository.
