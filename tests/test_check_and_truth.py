import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMONS_PY = ROOT / "commons.py"


def run_cli(store: Path, *args: str) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(COMMONS_PY), "--root", str(store), *args]
    return subprocess.run(cmd, text=True, capture_output=True, check=False)


class TestHumanOverBotTruthHierarchy(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name)
        run_cli(self.store, "register", "alice", "--type", "human", "--name", "Alice")
        run_cli(self.store, "register", "pr-miner", "--type", "job", "--name", "PR Miner")
        run_cli(self.store, "register", "claude-code", "--type", "agent", "--name", "Claude Code")

        added = run_cli(
            self.store,
            "add",
            "decisions/api-auth",
            "--source",
            "alice",
            "--recorder",
            "claude-code",
            "--kind",
            "decision",
            "--repos",
            "app-backend",
            "--summary",
            "Use short-lived JWTs for internal API auth",
            "--text",
            "All internal service calls authenticate with short-lived JWTs.",
        )
        self.assertEqual(added.returncode, 0, added.stderr)
        self.human_id = added.stdout.strip().splitlines()[0].split()[-1]

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_bot_inference_cannot_supersede_human_decision_but_can_flag_alternative(self) -> None:
        # Automated inference attempting to supersede human decision must fail
        blocked = run_cli(
            self.store,
            "add",
            "decisions/api-auth",
            "--source",
            "pr-miner",
            "--recorder",
            "pr-miner",
            "--kind",
            "inference",
            "--repos",
            "app-backend",
            "--supersedes",
            self.human_id,
            "--because",
            "Saw API key header in PR #700",
            "--summary",
            "Internal API uses static API keys",
            "--text",
            "PR #700 used an API key header.",
        )
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("cannot supersede", blocked.stderr.lower())
        self.assertIn("--alternative", blocked.stderr)

        # Even if a human is named as source, kind=inference still cannot silently supersede human decision
        blocked_inf = run_cli(
            self.store,
            "add",
            "decisions/api-auth",
            "--source",
            "alice",
            "--recorder",
            "claude-code",
            "--kind",
            "inference",
            "--repos",
            "app-backend",
            "--supersedes",
            self.human_id,
            "--because",
            "Guessing from diff",
            "--summary",
            "Maybe static keys",
            "--text",
            "Uncertain inference.",
        )
        self.assertNotEqual(blocked_inf.returncode, 0)
        self.assertIn("cannot supersede", blocked_inf.stderr.lower())

        # Bot CAN flag a conflict via --alternative
        alt = run_cli(
            self.store,
            "add",
            "decisions/api-auth",
            "--source",
            "pr-miner",
            "--recorder",
            "pr-miner",
            "--kind",
            "inference",
            "--repos",
            "app-backend",
            "--alternative",
            self.human_id,
            "--summary",
            "PR #700 used static API key on webhook endpoint",
            "--text",
            "Possible exception to JWT rule on webhooks.",
        )
        self.assertEqual(alt.returncode, 0, alt.stderr)

    def test_bot_cannot_retire_human_decision_and_human_can_promote_bot_proposal(self) -> None:
        # Bot cannot retire a topic containing an authoritative human record
        blocked_retire = run_cli(
            self.store,
            "retire",
            "decisions/api-auth",
            "--recorder",
            "pr-miner",
            "--because",
            "Looks old",
        )
        self.assertNotEqual(blocked_retire.returncode, 0)
        self.assertIn("human", blocked_retire.stderr.lower())

        # Bot creates a new proposal; human CAN supersede/promote it to a decision
        proposal = run_cli(
            self.store,
            "add",
            "gotchas/worker-oom",
            "--source",
            "pr-miner",
            "--recorder",
            "pr-miner",
            "--kind",
            "inference",
            "--repos",
            "app-worker",
            "--summary",
            "Worker pods OOM above concurrency=8",
            "--text",
            "Extracted from PR #715.",
        )
        self.assertEqual(proposal.returncode, 0, proposal.stderr)
        proposal_id = proposal.stdout.strip().splitlines()[0].split()[-1]

        promoted = run_cli(
            self.store,
            "add",
            "gotchas/worker-oom",
            "--source",
            "alice",
            "--recorder",
            "alice",
            "--kind",
            "statement",
            "--repos",
            "app-worker",
            "--supersedes",
            proposal_id,
            "--because",
            "Confirmed during load test",
            "--summary",
            "Cap worker concurrency at 4 on 2GB pods",
            "--text",
            "Verified: concurrency > 4 triggers OOMKills under large CSV exports.",
        )
        self.assertEqual(promoted.returncode, 0, promoted.stderr)


class TestCommonsCheck(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name)
        run_cli(self.store, "register", "alice", "--type", "human", "--name", "Alice")
        run_cli(self.store, "register", "pr-miner", "--type", "job", "--name", "PR Miner")
        run_cli(
            self.store,
            "add",
            "decisions/db-engine",
            "--source",
            "alice",
            "--recorder",
            "alice",
            "--kind",
            "decision",
            "--repos",
            "*",
            "--summary",
            "Use Postgres 16",
            "--text",
            "Postgres 16 is standard across services.",
        )
        run_cli(
            self.store,
            "plan",
            "new",
            "upgrade-pg",
            "--title",
            "Upgrade Postgres",
            "--author",
            "alice",
            "--repos",
            "app-backend",
            "--summary",
            "Upgrade to 16.4",
            "--text",
            "Rolling upgrade steps.",
        )
        run_cli(
            self.store,
            "prompt",
            "new",
            "sentry-check",
            "--name",
            "Sentry Check",
            "--description",
            "Daily Sentry check",
            "--schedule",
            "0 8 * * 1-5",
            "--targets",
            "github-actions,claude-enterprise",
            "--safe-outputs",
            "write-digest",
            "--text",
            "Check Sentry errors.",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_check_passes_on_valid_store(self) -> None:
        res = run_cli(self.store, "check")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertIn("OK", res.stdout)

    def test_check_catches_hand_edited_truth_violation_and_mismatched_plan_status(self) -> None:
        # Grab human record ID
        read = json.loads(run_cli(self.store, "read", "decisions/db-engine", "--json").stdout)
        human_id = read["records"][0]["meta"]["id"]

        # Hand-craft a rogue bot file that tries to supersede the human decision
        rogue = self.store / "memories" / "decisions" / "db-engine--20261207-deadbf.md"
        rogue.write_text(
            "---\n"
            "id: 20261207-deadbf\n"
            "key: decisions/db-engine\n"
            "summary: Switch to SQLite\n"
            "source: pr-miner\n"
            "recorder: pr-miner\n"
            "kind: inference\n"
            "repos: [*]\n"
            "effective: 2026-12-07\n"
            "created: 2026-12-07T12:00:00Z\n"
            f"supersedes: {human_id}\n"
            "because: Automated guess\n"
            "---\n\n"
            "Rogue override.\n",
            encoding="utf-8",
        )

        # Put a 'done' status plan inside plans/active/
        bad_plan = self.store / "plans" / "active" / "stale-done.md"
        bad_plan.write_text(
            "---\n"
            "slug: stale-done\n"
            "title: Done plan left in active\n"
            "author: alice\n"
            "status: done\n"
            "repos: [*]\n"
            "summary: Forgot to archive\n"
            "created: 2026-12-07T12:00:00Z\n"
            "updated: 2026-12-07T12:00:00Z\n"
            "---\n\n"
            "Done.\n",
            encoding="utf-8",
        )

        res = run_cli(self.store, "check", "--json")
        self.assertNotEqual(res.returncode, 0)
        errors = json.loads(res.stdout)["errors"]
        joined = "\n".join(errors)
        self.assertIn("cannot supersede", joined.lower())
        self.assertIn("stale-done", joined)

    def test_check_catches_unsafe_github_actions_permissions_and_leaked_secrets(self) -> None:
        # Unsafe github-actions prompt with read-write permissions
        unsafe_prompt = self.store / "prompts" / "unsafe-job.md"
        unsafe_prompt.write_text(
            "---\n"
            "name: Unsafe Job\n"
            "description: Writes directly\n"
            "schedule: manual\n"
            "targets: [github-actions]\n"
            "repos: [*]\n"
            "permissions: read-write\n"
            "safe_outputs: [create-pull-request]\n"
            "staged: true\n"
            "---\n\n"
            "Push directly to main.\n",
            encoding="utf-8",
        )

        # Memory containing a leaked GitHub personal access token
        leaked = self.store / "memories" / "gotchas" / "leaked-key--20261207-112233.md"
        leaked.parent.mkdir(parents=True, exist_ok=True)
        leaked.write_text(
            "---\n"
            "id: 20261207-112233\n"
            "key: gotchas/leaked-key\n"
            "summary: Debug note\n"
            "source: alice\n"
            "recorder: alice\n"
            "kind: statement\n"
            "repos: [*]\n"
            "effective: 2026-12-07\n"
            "created: 2026-12-07T12:00:00Z\n"
            "---\n\n"
            "Export token ghp_1234567890abcdefghijklmnopqrstuvwxyz before running.\n",
            encoding="utf-8",
        )

        res = run_cli(self.store, "check", "--json")
        self.assertNotEqual(res.returncode, 0)
        errors = json.loads(res.stdout)["errors"]
        joined = "\n".join(errors)
        self.assertIn("read-only", joined.lower())
        self.assertIn("secret", joined.lower())


if __name__ == "__main__":
    unittest.main()
