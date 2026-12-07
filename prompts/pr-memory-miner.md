---
name: PR Memory Miner
description: Extract 0-2 durable cross-repo gotchas or decisions from a merged PR into reviewable inference proposals.
schedule: event
targets: [github-actions]
repos: ["*"]
permissions: read-only
safe_outputs: [create-pull-request]
staged: true
---

# PR Memory Miner

You are running in a **read-only** sandbox analyzing a recently merged pull request.

## Goal

Identify **0 to 2** genuinely durable, reusable team memories that would save teammates' coding agents from repeating mistakes or burning tokens in future sessions.

**Zero proposals is a great run.** Skip routine feature code, refactors, style tweaks, and repo-local build steps that belong in `CLAUDE.md`.

## What Qualifies

- A non-obvious runtime or infrastructure **gotcha** (`gotchas/<slug>`) discovered during the PR (e.g., migration lock behavior, env-var trap, third-party API quirk).
- A cross-repo **architectural decision** (`decisions/<slug>`) or contract change affecting other services/SDKs.
- A team-wide **convention** (`conventions/<slug>`) explicitly agreed upon in PR review comments.

## Rules

1. Run `commons search <keywords>` first against the current `agentic-commons` checkout to avoid duplicates.
2. **Never supersede human-authored decisions.** All records you propose MUST use `--kind inference` and `--source pr-miner`. If a PR appears to contradict an existing live human record, propose an `--alternative <live-id>` instead of `--supersedes`.
3. Never include secrets, tokens, private URLs, or personal details.
4. Keep each summary ≤100 characters and each body under 8 lines, citing the PR URL in `--ref`.

## Output Format (Safe Outputs Buffer)

Write a JSON array to `safe_output.json` (empty array `[]` when nothing qualifies):

```json
[
  {
    "key": "gotchas/example-slug",
    "repos": ["target-repo"],
    "summary": "Concise one-line takeaway",
    "text": "2-5 lines explaining the gotcha and how to avoid it.",
    "ref": "https://github.com/ORG/REPO/pull/123",
    "review_after": "YYYY-MM-DD",
    "alternative_to": null
  }
]
```
