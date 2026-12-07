---
name: Team Commons Setup
description: Interactive onboarding prompt for an AI agent to create and seed your team's private agentic-commons repository.
schedule: manual
targets: [local]
repos: ["*"]
permissions: read-only
safe_outputs: [none]
staged: true
---

# Team Setup Prompt

Paste the prompt below into any AI coding agent that can run commands (Claude Code, Codex, Gemini CLI, or Cursor) to bootstrap your team's private `agentic-commons` repository.

```text
Set up a private shared engineering commons for my team using the template at
https://github.com/mcrimi/agentic-commons. Work step by step and explain each step in one short sentence.

1. Check that git, python3 (3.8+), and the GitHub CLI (gh) are installed and authenticated (gh auth status).
   If gh is unavailable, ask me to click "Use this template" on GitHub, choose Private, create our team repo
   (e.g. ORG/team-commons), and share its URL so you can clone it.
2. Create our private repo from the template and clone it locally:
     gh repo create ORG/team-commons --private --template mcrimi/agentic-commons --clone
   Always keep the team repo private.
3. Run ./install.sh --hooks inside the cloned repo (if I use Claude Code) or ./install.sh for skills only.
4. Read AGENTS.md, then ask me these questions one at a time and wait for each answer:
   a. Who are the engineers on the team (names + GitHub handles) and which coding agents do we use?
      Register each person and agent with `./commons register`.
   b. Which code repositories should this commons span (e.g., backend, frontend, worker, sdk)?
   c. What are 3-5 cross-repo decisions or recurring gotchas everyone keeps re-explaining to their agents?
      (Keep repo-local build/lint instructions in each repo's CLAUDE.md, not here.)
   d. Do we have recurring ops or digest prompts (e.g., Sentry, analytics, traces, weekly hygiene) we want
      to version in `prompts/` right away?
5. Record the initial memories and prompts using `./commons add` and `./commons prompt new` following AGENTS.md.
   Run `./commons check` to verify everything passes.
6. Show me the summary of created files before committing. Push only when I confirm, and remind me to copy
   `ci/commons-tests.yml` into `.github/workflows/` once ready.
```
