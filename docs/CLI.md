# CLI Reference

Invoke via `./commons` (or `python3 commons.py`). Pass `--root PATH` or set `COMMONS_ROOT` to target a store outside the repository directory.

---

## Actors

### `commons register`
Register a `human`, `agent`, or `job` actor under `actors/<id>.json`.

```sh
./commons register alice --type human --name "Alice Martin" --handle amartin
./commons register claude-code --type agent --name "Claude Code" --model claude-sonnet-4-6
./commons register pr-miner --type job --name "PR Memory Miner"
```

Pass `--update` to modify an existing actor.

### `commons actors`
List registered actors (`--json` for structured output).

---

## Memories

Valid categories: `decisions`, `gotchas`, `conventions`, `context`.  
Valid evidence kinds: `decision`, `quote`, `statement`, `inference`.

### `commons add`
Write a new immutable memory file (`memories/<category>/<slug>--<id>.md`).

```sh
./commons add gotchas/staging-migrations \
  --source alice \
  --recorder claude-code \
  --kind statement \
  --repos acme-api,acme-worker \
  --effective 2026-12-07 \
  --review-after 2027-03-07 \
  --ref "acme-api PR #412" \
  --aliases "migrations,db-lock" \
  --summary "Staging DB migrations require ZERO_DOWNTIME=1" \
  --text "Running migrations without ZERO_DOWNTIME=1 locks the jobs table."
```

- Pass `--text -` to read body from stdin, or `--file PATH` to read from a file.
- Updating an existing live topic requires `--supersedes <live-id> --because "<reason>"` or `--alternative <live-id>`.
- **Human > Bot rule:** automated actors (`type != human`) and `kind: inference` records cannot `--supersedes` an authoritative human record; use `--alternative <live-id>` instead.

### `commons read`
Display live record(s) for `<category>/<slug>`. Flags `CONFLICT` when multiple live records exist.

```sh
./commons read gotchas/staging-migrations
./commons read decisions/queue-broker --history
./commons read decisions/queue-broker --json
```

### `commons list`
List active topics.

```sh
./commons list
./commons list --category gotchas --repo acme-api
./commons list --include-retired --json
```

### `commons retire`
Archive a topic by writing an immutable retirement marker (history is never deleted). Only `human` recorders can retire topics with human-authored live records.

```sh
./commons retire conventions/old-rule \
  --recorder alice \
  --because "Moved into acme-api CLAUDE.md" \
  --into conventions/new-rule
```

---

## Plans

### `commons plan new` (alias: `plans`)
Create or refresh an active work beacon in `plans/active/<slug>.md`.

```sh
./commons plan new jwt-rotation \
  --title "Short-lived JWT token rotation" \
  --author bob \
  --repos acme-api,acme-sdk \
  --branch feat/jwt-rotation \
  --areas "auth/,middleware/" \
  --summary "Replacing opaque tokens with rotating 15m JWTs" \
  --text "Phase 1: dual-token verification in acme-api."
```

Pass `--update` to update an existing active plan.

### `commons plan list` / `read` / `close`
```sh
./commons plans list --repo acme-api
./commons plan read jwt-rotation
./commons plan close jwt-rotation --status done --note "Merged in PR #510."
```

Closing moves the file cleanly from `plans/active/` to `plans/archive/`.

---

## Prompts

### `commons prompt new` (alias: `prompts`)
Create a `gh-aw`-style versioned prompt in `prompts/<slug>.md`.

```sh
./commons prompt new sentry-daily-triage \
  --name "Sentry Daily Triage" \
  --description "Daily summary of production Sentry regressions." \
  --schedule "0 8 * * 1-5" \
  --targets github-actions,claude-enterprise \
  --repos acme-api,acme-worker \
  --permissions read-only \
  --safe-outputs write-digest,create-issue \
  --staged true \
  --tools sentry,logfire \
  --text "Inspect unresolved Sentry issues from the last 24h..."
```

Prompts targeting `github-actions` must declare `--permissions read-only`.

### `commons prompt list` / `show`
```sh
./commons prompts list --target claude-enterprise
./commons prompts show sentry-daily-triage
./commons prompts show sentry-daily-triage --body-only
```

`--body-only` strips YAML frontmatter so the clean Markdown instructions can be piped directly into a CI runner or pasted into a Claude Enterprise Project.

---

## Retrieval, Review & Validation

### `commons context`
Emit a token-budgeted brief scoped to the auto-detected git repo (from `--cwd` or current directory) plus global `*`.

```sh
./commons context --cwd /path/to/acme-api
./commons context --repo acme-api
./commons context --all
```

### `commons recall`
Noise-gated prompt hook lookup. Prints up to `--limit` (default 4) clear repo-scoped matches, or empty stdout on unrelated prompts.

```sh
./commons recall "how do we run staging migrations safely?" --repo acme-api
```

### `commons search`
Ranked keyword search across live memories and active plans.

```sh
./commons search staging migrations
./commons search retry jitter --repo acme-sdk --json
```

### `commons review`
List open conflicts, stale memories (`review_after < as_of`), stale active plans (`>14d`), and unreviewed bot `inference` proposals.

```sh
./commons review
./commons review --as-of 2026-12-07 --stale-plan-days 14 --json
```

### `commons check`
Validate all actors, memories, plans, prompts, Human > Bot truth rules, `read-only` CI prompt requirements, and secret hygiene. Exits non-zero on any failure.

```sh
./commons check
./commons check --json
```
