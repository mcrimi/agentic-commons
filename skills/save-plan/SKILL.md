---
name: save-plan
description: >-
  Publish, update, or close an in-flight implementation plan in agentic-commons
  (plans/active/ -> plans/archive/) so teammates' coding agents see active work
  before assumptions collide. Use when the engineer invokes /save-plan.
---

# /save-plan

Keep active plans visible across the team as lightweight collision beacons, and distill durable memories when a plan closes.

## Publishing or Updating an Active Plan

1. Check overlapping work first: `commons plans list --repo <repo>`
2. Publish or update via CLI:
   ```sh
   commons plan new <slug> \
     --title "<short title>" \
     --author <engineer-id> \
     --repos <repo-or-star> \
     --branch "<git-branch>" \
     --areas "<path1/,path2/>" \
     --summary "<one-line summary of what is changing>" \
     --text "<concise plan: goal, touched areas, open risks>"
   ```
   Pass `--update` when refreshing an existing active plan.
3. Run `commons check` and commit in the commons repo.

## Closing a Plan

When work merges or is abandoned:
1. Close and archive:
   ```sh
   commons plan close <slug> --status done --note "Merged in PR #<N>."
   ```
2. **Distill before finishing:** Ask the engineer whether 1–2 durable decisions or gotchas from this plan should be saved via `/capture-decision` or `/memorize`. Only write what they explicitly approve.
3. Run `commons check` and commit.
