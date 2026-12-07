# Agent Operating Rules (AGENTS.md)

This repository is an **agentic-commons** store: a git-native shared home for one engineering team's cross-repo **memories**, **active plans**, and **versioned prompts**.

## Boundary: Per-Repo `CLAUDE.md` vs. `agentic-commons`

| Put it in per-repo `CLAUDE.md` | Put it in `agentic-commons` |
|---|---|
| Build, test, and lint commands | Cross-repo architectural decisions (`memories/decisions/`) |
| Local folder layout and code style | Runtime & environment gotchas (`memories/gotchas/`) |
| Single-repo setup instructions | Team-wide norms & contracts (`memories/conventions/`) |
| | Shared system/service context (`memories/context/`) |
| | Active in-flight implementation plans (`plans/active/`) |
| | Scheduled & reusable AI prompts (`prompts/`) |

## Reading

1. Start sessions with `./commons context --cwd "$(pwd)"` to load only entries scoped to the current git repo plus global (`*`).
2. Pull full details on demand with `./commons read <category>/<slug>` or `./commons search <words>`.
3. Check `Active Plans (In-Flight)` before making structural edits so parallel agents don't make conflicting assumptions.
4. Treat `[STALE]` entries as hints to verify against current code; treat `[CONFLICT]` entries by surfacing both live records to the engineer.

## Writing

1. **Strictly opt-in from laptops:** Never silently upload raw chat transcripts or commit memories without explicit engineer approval (`/memorize`, `/capture-decision`, `/save-plan`, or explicit confirmation of a wrap-up nudge).
2. **Never edit existing memory files in place:**
   - Replace a live record with `./commons add <key> --supersedes <live-id> --because "<reason>" ...`
   - Record a competing account or bot observation with `--alternative <live-id>`
   - Retire obsolete topics with `./commons retire <key> --recorder <human-id> --because "<reason>"`
3. **Human > Bot truth hierarchy:**
   - Automated jobs and `kind: inference` records **cannot** supersede or retire authoritative human records (`type: human` + `kind` in `decision|quote|statement`).
   - Bots must use `--alternative <live-id>` to flag conflicts for human review.
4. **Safe Outputs for CI prompts:**
   - Prompts targeting `github-actions` must declare `permissions: read-only` and declare any mutations in `safe_outputs`.
   - New automated workflows default to `staged: true` (dry-run) until signal quality is verified.
5. **Always validate before committing:**
   ```sh
   ./commons check
   ```
   Never commit secrets, API tokens, or private keys (`./commons check` scans for common secret patterns).
