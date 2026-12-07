---
id: 20261207-c85b68
key: gotchas/staging-migrations
summary: Staging DB migrations require ZERO_DOWNTIME=1
source: alice
recorder: claude-code
kind: statement
repos: [acme-api, acme-worker]
effective: 2026-11-10
created: "2026-12-07T15:10:09Z"
review_after: 2027-02-10
ref: "acme-api PR #412"
aliases: [migrations, db-lock]
---

Running migrations on staging without ZERO_DOWNTIME=1 acquires an access-exclusive lock on the jobs table and stalls active workers.
