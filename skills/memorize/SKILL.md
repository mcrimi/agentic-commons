---
name: memorize
description: >-
  Explicitly capture a reusable codebase gotcha, cross-repo convention, or
  operational fact into agentic-commons. Use when the engineer invokes
  /memorize or approves saving a hard-won lesson from the current session.
---

# /memorize

Capture a durable, reusable lesson into `agentic-commons` with provenance.

## Steps

1. **Check the boundary:** Confirm this belongs in `agentic-commons` (cross-repo gotcha, runtime pitfall, convention, or shared context) rather than a single repo's `CLAUDE.md` (local build/lint instructions).
2. **Search first:** Run `commons search <keywords>` to see if a live topic already exists.
3. **Draft and confirm with the engineer** (keep it crisp — 2–5 lines):
   - Category & slug: `gotchas/<slug>`, `conventions/<slug>`, or `context/<slug>`
   - Repos scope: detected repo name(s) or `*`
   - Summary (≤100 chars) + body + optional `--review-after YYYY-MM-DD` (default +90 days for gotchas!)
   - Source actor (the engineer) + evidence kind (`statement` or `quote`) + `--ref` (PR/issue/file link)
4. **Write via CLI (never edit prior records in place):**
   ```sh
   commons add gotchas/<slug> \
     --source <engineer-id> \
     --recorder <agent-id> \
     --kind statement \
     --repos <repo-or-star> \
     --review-after <YYYY-MM-DD> \
     --ref "<PR or context>" \
     --summary "<short one-line summary>" \
     --text "<concise explanation>"
   ```
   If updating an existing live topic, pass `--supersedes <live-id> --because "<why>"`.
5. **Validate & commit in the commons repo:**
   ```sh
   commons check
   ```
   Stage only the new file in the commons repo and commit with a clear message (e.g., `memory: add gotchas/<slug>`). Do not push unless asked.
