---
id: 20261207-0788e3
key: conventions/structured-logging
summary: All services log JSON with trace_id and workspace_id
source: alice
recorder: alice
kind: decision
repos: ["*"]
effective: 2026-10-15
created: "2026-12-07T15:10:09Z"
---

Every backend and worker service emits structured JSON logs containing trace_id and workspace_id so Logfire and Sentry correlate cleanly.
