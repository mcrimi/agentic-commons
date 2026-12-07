# CI Automation & Dual-Target Prompts

`agentic-commons` ships ready-to-enable GitHub Actions templates in `ci/` and matching prompt files in `prompts/`. Move any workflow into `.github/workflows/` when your team is ready to turn it on.

## Rollout Order (Recommended)

### Step 1: Validation on Every Push & PR (`ci/commons-tests.yml`)
Enable this on Day 1:

```sh
mkdir -p .github/workflows
cp ci/commons-tests.yml .github/workflows/commons-tests.yml
```

Runs `./commons check` (schema integrity, actor links, Human > Bot truth hierarchy, `read-only` prompt rules, and secret scanning) plus the full `unittest` suite on every push and pull request.

### Step 2: Safe-Outputs PR Memory Miner (`ci/pr-memory-miner.yml`)
Turn this on once your team's local hooks (`./install.sh --hooks`) are active and useful.

Inspired by **GitHub Agentic Workflows (`gh-aw`)**, it separates *thinking* from *acting* across two jobs:
1. **`analyze` (`permissions: contents: read`):** runs your LLM runner with `prompts/pr-memory-miner.md` (`commons prompts show pr-memory-miner --body-only`) inside a strictly read-only container with zero write tokens. Writes 0–2 proposed memories to `safe_output.json`.
2. **`apply-safe-outputs`:** runs `commons add --kind inference` and `commons check` against `safe_output.json`. Because `commons` enforces the **Human > Bot** hierarchy and secret scanning, a bot proposal can never silently supersede a human decision or leak a token.

**Start in `staged: true` dry-run mode (the default):**
- Pilot on **one** primary code repo first for one week.
- Proposals print to the GitHub Actions Step Summary without opening PRs.
- Once >70% of proposals are genuinely useful, flip `staged: false` to let the workflow open tiny reviewable PRs for 5-second human approval.

### Step 3: Weekly Freshness Sweep (`ci/weekly-freshness.yml`)
Runs every Monday morning (`0 9 * * 1`), executing `commons check` and `commons review` to surface:
- Open conflicts (`--alternative` records)
- Stale memories past `review_after`
- Stalled active plans untouched for >14 days
- Bot `inference` proposals waiting for human promotion or retirement

Pair with `prompts/weekly-freshness.md` to synthesize a short team digest and spot stable repo-local memories ready to graduate into a repo's `CLAUDE.md`.

---

## Using `prompts/` with Both GitHub Actions and Claude Enterprise

Every file in `prompts/<slug>.md` carries YAML frontmatter declaring its metadata (`schedule`, `targets`, `repos`, `permissions`, `safe_outputs`, `staged`, `tools`) followed by plain Markdown instructions.

- **In GitHub Actions:** run `./commons prompts show <slug> --body-only` to extract clean instructions without frontmatter.
- **In Claude Enterprise Projects** (e.g., a shared scheduled project querying Sentry, analytics, or trace tools): connect your private GitHub repository or copy the `--body-only` output directly, while keeping the repo as the single reviewed, versioned source of truth.
- **Validation:** `./commons check` verifies every prompt in `prompts/` has valid targets, safe outputs, boolean `staged`, non-empty instructions, and `permissions: read-only` whenever `github-actions` is targeted.
