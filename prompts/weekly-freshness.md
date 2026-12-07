---
name: Weekly Freshness Sweep & Digest
description: Audit stale memories, stalled active plans, open conflicts, and unreviewed bot proposals into a weekly team digest.
schedule: "0 9 * * 1"
targets: [github-actions, claude-enterprise]
repos: ["*"]
permissions: read-only
safe_outputs: [write-digest, create-pull-request]
staged: true
---

# Weekly Freshness Sweep & Digest

You are running a weekly hygiene audit of `agentic-commons`.

## Steps

1. Run `commons review` and `commons check` against the repository.
2. Inspect:
   - **Open conflicts** (`--alternative` records awaiting human resolution)
   - **Stale memories** (past `review_after`)
   - **Stale active plans** (not updated in >14 days — should they be archived as `done` or `abandoned`?)
   - **Bot proposals** (`kind: inference` records still awaiting human promotion or retirement)
   - **Graduation candidates**: repo-local memories that have stabilized and belong in that repo's `CLAUDE.md` instead of `agentic-commons`.
3. Produce a concise Markdown digest (<60 lines) grouped into:
   - Needs human decision (conflicts & bot proposals)
   - Needs freshness check or archival (stale memories & plans)
   - Suggested `CLAUDE.md` promotions
   - Summary stats (`commons list` + `commons plans list`)

## Rules

- **Never delete or silently retire human-authored records.** Propose retirements or resolutions as recommendations in the digest (or in a small reviewable PR when `staged: false`).
- Keep the digest scannable in under 2 minutes.
