# Why agentic-commons

When a single engineer adopts AI coding agents, personal memory solves continuity across chats (see [agent-memory-ledger](https://github.com/mcrimi/agent-memory-ledger)). When an entire engineering team adopts coding agents, a different set of failures shows up:

1. **Siloed discoveries & repeated token spend.** Engineer A spends 30 minutes and 100k tokens debugging a staging migration lock or an undocumented API contract. Tomorrow, Engineer B's agent hits the exact same wall and burns another 100k tokens rediscovering it.
2. **In-flight collisions.** Four engineers running parallel coding agents across multiple repos make conflicting architectural assumptions *this week* because implementation plans live inside local chat histories until PRs collide.
3. **Prompt drift across surfaces.** Recurring ops prompts (Sentry triage, analytics digests, trace audits) end up copy-pasted inside shared chat projects with no diff history, code review, or way to run them in CI.
4. **The team-wiki graveyard.** Traditional wikis and monolithic `CLAUDE.md` files rot silently: everyone stops trusting them after one stale note misleads an agent, and bloated context files burn tokens on every prompt.

## Design Choices

### 1. Git-Native, Zero Servers
No Postgres, no pgvector, no hosted SaaS backend, no extra credentials for a small engineering team to maintain. Every memory, active plan, and prompt is a plain Markdown file with simple YAML frontmatter in one private GitHub repository. Standard `git pull`, PR review, `git blame`, and `git revert` work out of the box — and any coding agent that can run a shell command can use it.

### 2. Clean Boundary with Per-Repo `CLAUDE.md`
Per-repo `CLAUDE.md` / `AGENTS.md` files are already the right place for static, repo-local mechanics (build, test, lint commands, folder conventions). `agentic-commons` never competes with them. It owns what per-repo files are bad at:
- Cross-repo architectural decisions (`memories/decisions/`)
- Runtime and operational gotchas (`memories/gotchas/`)
- Team-wide conventions & shared service context (`memories/conventions/`, `memories/context/`)
- Active in-flight work beacons (`plans/active/`)
- Dual-target scheduled and reusable prompts (`prompts/`)

### 3. Repo-Scoped Context & Noise-Gated Recall
Dumping an entire team's knowledge base into every prompt defeats the goal of saving tokens.
- `commons context` automatically detects the current git repository from `origin` and loads **only** entries scoped to that repo plus global (`*`), keeping session startup briefs short and focused.
- `commons recall` applies a strict relevance threshold and emits **nothing** on casual or unrelated prompts.

### 4. One File per Record + Human > Bot Truth Hierarchy
Every memory revision is written as a new immutable file (`memories/<category>/<slug>--<id>.md`). Four engineers committing memories on the same afternoon never hit merge conflicts.

More importantly, automated jobs (like PR-mining CI) operate under a strict **Human > Bot** hierarchy enforced in both `commons add` and `commons check`:
- Authoritative human records (`type: human` + `kind` in `decision|quote|statement`) can never be silently superseded or retired by an automated `job` or `inference` record.
- Bots that observe a discrepancy must use `--alternative <live-id>`, surfacing an explicit `[CONFLICT]` in `commons read` and `commons review` for a human engineer to settle.

### 5. Strictly Opt-In from Laptops, Safe Outputs in CI
Developers stop trusting tools that silently upload their local chat transcripts. Local capture is strictly opt-in (`/memorize`, `/capture-decision`, `/save-plan`, assisted by a lightweight wrap-up reminder). When you enable automated CI workflows, they follow the **Safe Outputs** pattern inspired by GitHub Agentic Workflows (`gh-aw`): read-only LLM execution separated from gated PR creation, defaulting to `staged: true` dry-run mode until signal quality is proven.
