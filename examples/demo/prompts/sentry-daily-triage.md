---
name: Sentry Daily Triage
description: Daily weekday summary of new production Sentry regressions and Logfire spikes.
schedule: 0 8 * * 1-5
targets: [github-actions, claude-enterprise]
repos: [acme-api, acme-worker]
permissions: read-only
safe_outputs: [write-digest, create-issue]
staged: true
tools: [sentry, logfire]
---

Review unresolved Sentry issues from the last 24 hours across acme-api and acme-worker.\nCross-check against known gotchas in memories/gotchas/ before flagging an alert.\nGroup results into: Critical regressions, Recurring noise, and Suggested follow-ups.
