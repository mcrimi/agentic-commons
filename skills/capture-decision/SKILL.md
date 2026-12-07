---
name: capture-decision
description: >-
  Explicitly record an architectural or product engineering decision into
  agentic-commons under memories/decisions/. Use when the engineer invokes
  /capture-decision or settles a non-obvious design trade-off the team's agents
  must respect.
---

# /capture-decision

Record an authoritative team decision (`kind: decision`) so teammates and their agents don't revisit settled trade-offs or make conflicting assumptions.

## Steps

1. **Search first:** Run `commons search <keywords>` to check for an existing decision on this topic.
2. **Draft a compact ADR-style entry** and confirm with the engineer:
   - Key: `decisions/<slug>`
   - Repos scope: affected repo(s) or `*`
   - Summary: one-line statement of the decision
   - Body (keep short, concrete):
     - **Decision:** what we chose
     - **Why:** core constraint or trade-off
     - **Rejected alternatives:** 1–2 options we explicitly ruled out and why
     - **Consequences:** what future changes must respect
   - Source: the human engineer (`type: human`), `kind: decision`, plus `--ref` (PR/RFC/issue).
3. **Write via CLI:**
   ```sh
   commons add decisions/<slug> \
     --source <engineer-id> \
     --recorder <agent-id> \
     --kind decision \
     --repos <repo-or-star> \
     --ref "<PR/RFC>" \
     --summary "<one-line decision>" \
     --text "<concise ADR body>"
   ```
   If revising a prior live decision, pass `--supersedes <live-id> --because "<what changed>"`.
4. **Validate & commit:** Run `commons check`, commit the new record in the commons repo, and do not push unless asked.
