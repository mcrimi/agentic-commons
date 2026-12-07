---
slug: jwt-rotation
title: Short-lived JWT token rotation
author: bob
status: active
repos: [acme-api, acme-sdk]
summary: Migrating opaque API tokens to rotating 15m JWTs
created: "2026-12-07T15:10:09Z"
updated: "2026-12-07T15:10:09Z"
branch: feat/jwt-rotation
areas: [auth/, middleware/]
---

Phase 1: dual-token verification in acme-api.\nPhase 2: refresh flow in acme-sdk.\nWatchout: avoid modifying auth/middleware.py until PR #510 lands.
