# agentic-commons File Formats

All records use plain Markdown with a simple YAML frontmatter subset (scalars, quoted strings, booleans, inline/block lists) parsed with zero external dependencies by `commons.py`.

## 1. Actors (`actors/<id>.json`)

Every human engineer, coding agent, and CI job referenced as a `source`, `recorder`, or plan `author` has one JSON file:

```json
{
  "id": "alice",
  "type": "human",
  "name": "Alice Martin",
  "handle": "amartin",
  "registered": "2026-12-07T15:00:00Z"
}
```

- `type`: `human` | `agent` | `job`
- **Truth rule:** `human` actors authoring `decision`, `quote`, or `statement` records are **authoritative**. Non-human actors or `inference` records cannot supersede or retire authoritative records.

## 2. Memories (`memories/<category>/<slug>--<id>.md`)

One immutable file per revision. Concurrent writes from teammates never conflict in git.

- **Categories:** `decisions`, `gotchas`, `conventions`, `context`
- **Evidence kinds:** `decision`, `quote`, `statement`, `inference`

```markdown
---
id: 20261207-a1b2c3
key: gotchas/staging-migrations
summary: Staging migrations require ZERO_DOWNTIME=1 to avoid locking jobs
source: alice
recorder: claude-code
kind: statement
repos: [acme-api, acme-worker]
effective: 2026-12-07
created: 2026-12-07T15:10:00Z
review_after: 2027-03-07
ref: "https://github.com/acme/acme-api/pull/412"
aliases: [django-migrations, db-lock]
---

Running migrations on staging without `ZERO_DOWNTIME=1` acquires an access
exclusive lock on the `jobs` table and stalls active workers.
```

Lifecycle fields (always written as a new additive file):
- `supersedes: <live-id>` + `because: "<reason>"` — replaces a live record.
- `alternative_to: <live-id>` — records a competing claim, surfacing `[CONFLICT]` in `commons read` and `commons review`.
- `record_type: retirement` + `retires: [<live-ids>]` + `because: "<reason>"` (+ optional `into: <category>/<slug>`) — hides the topic while keeping full git history.

## 3. Plans (`plans/active/<slug>.md` and `plans/archive/<slug>.md`)

Lightweight work-in-progress beacons surfaced automatically in `commons context --repo <name>`.

```markdown
---
slug: jwt-rotation
title: Short-lived JWT token rotation
author: bob
status: active
repos: [acme-api, acme-sdk]
branch: feat/jwt-rotation
areas: [auth/, middleware/]
summary: Replacing opaque API tokens with rotating 15m JWTs
created: 2026-12-07T10:00:00Z
updated: 2026-12-07T14:30:00Z
---

Rolling out dual-token verification first so SDK clients do not break.
```

- `status` must be `active` inside `plans/active/` and `done` or `abandoned` inside `plans/archive/`.
- Closing a plan (`commons plan close <slug>`) moves it cleanly into `plans/archive/`.

## 4. Prompts (`prompts/<slug>.md`)

`gh-aw`-style Markdown prompts usable by both **GitHub Actions** and **Claude Enterprise Projects**:

```markdown
---
name: Sentry Daily Triage
description: Summarize new production error spikes and ignore known quirks.
schedule: "0 8 * * 1-5"
targets: [github-actions, claude-enterprise]
repos: [acme-api, acme-worker]
permissions: read-only
safe_outputs: [write-digest, create-issue]
staged: true
tools: [sentry, logfire]
---

Inspect unresolved Sentry issues from the last 24 hours...
```

- `targets`: subset of `github-actions`, `claude-enterprise`, `local`
- `permissions`: `read-only` (required whenever `github-actions` is in `targets`) or `read-write`
- `safe_outputs`: subset of `none`, `create-pull-request`, `create-issue`, `add-comment`, `write-digest`
- `staged`: `true` (dry-run default) or `false`
- Run `commons prompts show <slug> --body-only` to strip frontmatter cleanly for piping into a runner or pasting into Claude Enterprise.
