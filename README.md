<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <img alt="Agentic Commons: shared memory, active plans, and prompts for engineering teams" src="assets/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Python 3.8+" src="https://img.shields.io/badge/python-3.8%2B-3776ab.svg">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-brightgreen.svg">
  <a href="#tests"><img alt="Tests: 27 passing" src="https://img.shields.io/badge/tests-27%20passing-brightgreen.svg"></a>
</p>

Engineers using AI coding agents work in silos: architectural decisions, runtime gotchas, and implementation plans stay trapped inside local chats, while teammates' agents make conflicting assumptions and burn tokens re-answering the same questions. Meanwhile, recurring AI ops prompts end up copy-pasted across chat projects with no version control.

**agentic-commons** gives one engineering team a single shared home: a **private GitHub repository** of plain Markdown files for **shared team memory**, **active in-flight plans**, and **versioned prompts**. Built on the provenance-ledger design of [agent-memory-ledger](https://github.com/mcrimi/agent-memory-ledger), with zero servers and zero external dependencies.

## Quick start

You need a GitHub account, Python 3.8+, and any AI coding agent that can run shell commands (Claude Code, Codex, Gemini CLI, Cursor).

**Option 1: let your agent do it (easiest).** Copy the prompt in [prompts/setup.md](prompts/setup.md) and paste it into your agent. It creates your team's private repo, installs skills and hooks, registers your team, and helps seed your first memories and prompts.

**Option 2: one command.** With the [GitHub CLI](https://cli.github.com) logged in, replace `ORG/team-commons` with your org and repo name:

```sh
gh repo create ORG/team-commons --private --template mcrimi/agentic-commons --clone
cd team-commons
./install.sh --hooks
```

**Option 3: by hand.**

1. Click the green **Use this template** button at the top of this page → **Create a new repository**.
2. Name it (e.g. `team-commons`) and choose **Private**. Team memories and ops prompts belong in a private repo.
3. Clone it locally and run `./install.sh --hooks` (for Claude Code skills + hooks) or `./install.sh` (skills only).
4. Register your team and agents with `./commons register`, then validate with `./commons check`.

## Everyday use

Talk to your coding agent normally. Reading happens automatically via repo-scoped hooks; writing from laptops is strictly opt-in:

| You say | What happens |
|---|---|
| *(Start a coding session in `repo-api`)* | `commons context` loads active plans, conventions, and gotchas scoped to `repo-api` + `*` (hiding unrelated repos). |
| «How do we run staging migrations safely?» | `commons recall` surfaces the matching gotcha automatically — and stays silent on unrelated prompts. |
| `/memorize` | Captures a reusable gotcha, convention, or operational fact as an immutable record with provenance. |
| `/capture-decision` | Records a compact ADR-style decision (`kind: decision`) that teammates' agents must respect. |
| `/save-plan` | Publishes or updates an in-flight beacon in `plans/active/` so parallel agents see what you're changing, and archives it on close. |
| «Show me the Sentry triage prompt.» | `commons prompts show sentry-daily-triage --body-only` outputs clean instructions for CI or Claude Enterprise. |
| «What needs team review?» | `commons review` flags open conflicts, stale memories, stalled active plans, and bot proposals. |

## How it works

```mermaid
flowchart LR
    subgraph Team["Engineers' agents, any vendor"]
        direction TB
        E1["Dev A (repo-api)"]
        E2["Dev B (repo-sdk)"]
        E3["Dev C (repo-worker)"]
    end
    R[("Private git repo<br/>memories/ · plans/ · prompts/")]
    CI["GitHub Actions / Claude Enterprise<br/>read-only + Safe Outputs"]

    R ==>|"repo-scoped context & noise-gated recall"| Team
    Team -.->|"opt-in: /memorize, /capture-decision, /save-plan"| R
    R -->|"commons prompts show --body-only"| CI
    CI -.->|"staged: true dry-run -> reviewable PR"| R
```

- **Repo-scoped reading.** `commons context --cwd "$(pwd)"` auto-detects the current git repository from `origin` and loads only matching memories, active plans, and global (`*`) entries — keeping startup token budgets tight.
- **Strictly opt-in laptop capture.** Nothing silently uploads raw chat transcripts. Engineers share explicitly via `/memorize`, `/capture-decision`, `/save-plan`, assisted by a lightweight wrap-up reminder when a repo has uncommitted changes.
- **Zero merge conflicts.** Every memory revision is written to its own immutable file (`memories/<category>/<slug>--<id>.md`). Corrections use `--supersedes`; competing claims use `--alternative`; retirements append a marker without deleting history.
- **Human > Bot truth hierarchy.** Enforced directly in `commons add` and `commons check`: automated CI jobs and `inference` records can flag conflicts with `--alternative`, never overwrite or retire an engineer's decision.
- **Dual-target prompts & Safe Outputs.** Versioned prompts in `prompts/` use `gh-aw`-style Markdown + YAML frontmatter (`permissions: read-only`, `safe_outputs`, `staged: true`), serving both GitHub Actions and Claude Enterprise Projects from one source of truth.

<details>
<summary><b>Boundary: per-repo <code>CLAUDE.md</code> vs. <code>agentic-commons</code></b></summary>

Per-repo `CLAUDE.md` / `AGENTS.md` files stay the home for static, repo-local mechanics (build, test, lint, folder layout). `agentic-commons` holds everything that spans repos, changes over time, or shouldn't bloat a code repo:

| Put it in per-repo `CLAUDE.md` | Put it in `agentic-commons` |
|---|---|
| Build, test, and lint commands | Cross-repo architectural decisions (`memories/decisions/`) |
| Local folder layout and code style | Runtime & environment gotchas (`memories/gotchas/`) |
| Single-repo setup instructions | Team-wide norms & contracts (`memories/conventions/`) |
| | Shared system/service context (`memories/context/`) |
| | Active in-flight implementation plans (`plans/active/`) |
| | Scheduled & reusable AI prompts (`prompts/`) |

Read the full design rationale in [docs/WHY.md](docs/WHY.md).

</details>

<details>
<summary><b>Hooks: automatic repo-scoped context, recall & wrap-up nudge</b></summary>

`./install.sh --hooks` installs the four skills into `~/.claude/skills/` and idempotently wires three zero-dependency Claude Code hooks into `~/.claude/settings.json`:

- `hooks/session-start.sh` (`SessionStart`) — runs `commons context --cwd <repo>`
- `hooks/prompt-recall.sh` (`UserPromptSubmit`) — runs noise-gated `commons recall` (silent when nothing clearly matches)
- `hooks/stop-nudge.sh` (`Stop`) — lightweight opt-in wrap-up reminder when dirty git work exists (never writes or uploads anything)

Manual configuration and non-Claude harness instructions (Codex, Gemini CLI, Cursor): [hooks/README.md](hooks/README.md).

</details>

<details>
<summary><b>CI automation & Safe Outputs (PR memory mining + weekly freshness)</b></summary>

Ready-to-enable GitHub Actions templates live in `ci/`:

- `ci/commons-tests.yml` — runs `commons check` (schema, truth hierarchy, `read-only` prompt rules, secret scan) and the unit tests on every push and PR.
- `ci/pr-memory-miner.yml` + `prompts/pr-memory-miner.md` — two-job **Safe Outputs** workflow: a read-only agent extracts 0–2 `inference` proposals from a merged PR, then a separate gated job validates them with `commons check`. Defaults to `staged: true` (dry-run into GitHub Step Summary) so you can verify signal quality before opening PRs.
- `ci/weekly-freshness.yml` + `prompts/weekly-freshness.md` — weekly freshness sweep flagging conflicts, stale memories (`review_after`), stalled active plans, and unreviewed bot proposals.

Full rollout guide: [docs/CI.md](docs/CI.md).

</details>

<details>
<summary><b>Try the included multi-repo demo</b></summary>

A fictional 3-repo engineering team (`acme-api`, `acme-worker`, `acme-sdk`) is included under `examples/demo/`:

```sh
./commons --root examples/demo context --repo acme-api
./commons --root examples/demo recall "how do we run staging migrations safely?" --repo acme-api
./commons --root examples/demo prompts show sentry-daily-triage --body-only
./commons --root examples/demo review
./commons --root examples/demo check
```

</details>

<details>
<summary><b>CLI reference</b></summary>

| Command | What it does |
|---|---|
| `commons context [--repo NAME \| --all]` | Token-budgeted brief scoped to current git repo + `*` |
| `commons recall TEXT [--repo NAME]` | Noise-gated hook recall (≤4 clear matches, or empty stdout) |
| `commons search WORDS [--repo NAME]` | Ranked keyword search across live memories and active plans |
| `commons read CATEGORY/SLUG [--history]` | Live record(s) (flags `CONFLICT`) or full revision history |
| `commons add CATEGORY/SLUG ...` | Add immutable record (`--supersedes ID --because` or `--alternative ID`) |
| `commons retire CATEGORY/SLUG ...` | Retire topic without deleting history (humans only for human records) |
| `commons list [--category CAT] [--repo NAME]` | List active memory topics |
| `commons plan new \| list \| read \| close` | Manage active and archived in-flight plan beacons |
| `commons prompt new \| list \| show [--body-only]` | Manage dual-target prompts (`github-actions`, `claude-enterprise`, `local`) |
| `commons review [--as-of YYYY-MM-DD]` | Surface conflicts, stale memories/plans, and bot proposals |
| `commons check` | Validate schemas, links, Human > Bot truth rules, CI safety, and secrets |
| `commons register \| actors` | Register and list `human`, `agent`, and `job` actors |

Full CLI reference: [docs/CLI.md](docs/CLI.md). File schemas: [docs/FORMAT.md](docs/FORMAT.md). Agent rules: [AGENTS.md](AGENTS.md).

</details>

<details>
<summary><b>Repository layout</b></summary>

```text
AGENTS.md                  rules for agents reading and writing the commons
commons.py / commons       the CLI (Python 3.8+, standard library only)
install.sh                 links skills and optionally configures Claude Code hooks
assets/                    light and dark banners
actors/                    one JSON per human engineer, agent, or CI job
memories/                  decisions/ gotchas/ conventions/ context/
plans/                     active/ (in-flight beacons) and archive/
prompts/                   setup, PR memory miner, weekly freshness, team cron prompts
digests/                   optional outputs from scheduled sweeps
skills/                    agentic-commons, /memorize, /capture-decision, /save-plan
hooks/                     SessionStart, UserPromptSubmit recall, and opt-in Stop nudge
ci/                        ready-to-enable GitHub Actions workflows (Safe Outputs)
examples/demo/             fictional multi-repo team store to try things on
docs/                      WHY.md, FORMAT.md, CLI.md, CI.md
tests/                     python3 -m unittest discover -s tests -v
```

</details>

## Tests

```sh
python3 -m unittest discover -s tests -v
./commons check
./commons --root examples/demo check
```

To run validation and tests on every push and PR in your team's copy, copy `ci/commons-tests.yml` to `.github/workflows/commons-tests.yml`.

## License

[MIT](LICENSE). Use it, fork it, change it. Keep your team's commons private.
