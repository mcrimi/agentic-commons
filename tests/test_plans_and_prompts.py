import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMONS_PY = ROOT / "commons.py"


def run_cli(store: Path, *args: str, stdin: str = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(COMMONS_PY), "--root", str(store), *args]
    return subprocess.run(
        cmd,
        input=stdin,
        text=True,
        capture_output=True,
        check=False,
    )


class TestPlansLifecycle(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name)
        run_cli(self.store, "register", "alice", "--type", "human", "--name", "Alice")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_create_list_read_and_close_plan(self) -> None:
        created = run_cli(
            self.store,
            "plan",
            "new",
            "auth-token-rotation",
            "--title",
            "Migrate auth tokens to short-lived JWTs",
            "--author",
            "alice",
            "--repos",
            "app-backend,app-frontend",
            "--branch",
            "feat/jwt-rotation",
            "--areas",
            "auth/,middleware/",
            "--summary",
            "Replacing opaque session tokens with rotating JWTs",
            "--text",
            "1. Issue refresh tokens.\n2. Roll out dual verification.",
        )
        self.assertEqual(created.returncode, 0, created.stderr)
        active_file = self.store / "plans" / "active" / "auth-token-rotation.md"
        self.assertTrue(active_file.is_file())

        # Scoped listing matches target repo and hides unrelated repo
        scoped_hit = run_cli(self.store, "plans", "list", "--repo", "app-backend", "--json")
        self.assertEqual(scoped_hit.returncode, 0, scoped_hit.stderr)
        self.assertEqual(len(json.loads(scoped_hit.stdout)), 1)

        scoped_miss = run_cli(self.store, "plans", "list", "--repo", "other-repo", "--json")
        self.assertEqual(scoped_miss.returncode, 0, scoped_miss.stderr)
        self.assertEqual(json.loads(scoped_miss.stdout), [])

        # Read plan shows details
        read = run_cli(self.store, "plan", "read", "auth-token-rotation")
        self.assertEqual(read.returncode, 0, read.stderr)
        self.assertIn("feat/jwt-rotation", read.stdout)
        self.assertIn("Roll out dual verification.", read.stdout)

        # Close moves active -> archive and records status + note
        closed = run_cli(
            self.store,
            "plan",
            "close",
            "auth-token-rotation",
            "--status",
            "done",
            "--note",
            "Shipped in PR #610; recorded decision in decisions/jwt-rotation.",
        )
        self.assertEqual(closed.returncode, 0, closed.stderr)
        self.assertFalse(active_file.exists())
        archived_file = self.store / "plans" / "archive" / "auth-token-rotation.md"
        self.assertTrue(archived_file.is_file())

        # Default list hides archived; --include-archived returns it
        default_list = run_cli(self.store, "plan", "list", "--json")
        self.assertEqual(json.loads(default_list.stdout), [])

        all_list = run_cli(self.store, "plan", "list", "--include-archived", "--json")
        items = json.loads(all_list.stdout)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["status"], "done")

    def test_plan_rejects_duplicate_active_without_update(self) -> None:
        first = run_cli(
            self.store,
            "plan",
            "new",
            "pipeline-retries",
            "--title",
            "Pipeline retries",
            "--author",
            "alice",
            "--summary",
            "Add backoff",
            "--text",
            "Initial draft.",
        )
        self.assertEqual(first.returncode, 0, first.stderr)

        dup = run_cli(
            self.store,
            "plan",
            "new",
            "pipeline-retries",
            "--title",
            "Pipeline retries v2",
            "--author",
            "alice",
            "--summary",
            "Updated backoff",
            "--text",
            "Second draft.",
        )
        self.assertNotEqual(dup.returncode, 0)
        self.assertIn("already exists", dup.stderr)

        updated = run_cli(
            self.store,
            "plan",
            "new",
            "pipeline-retries",
            "--title",
            "Pipeline retries v2",
            "--author",
            "alice",
            "--summary",
            "Updated backoff",
            "--text",
            "Second draft.",
            "--update",
        )
        self.assertEqual(updated.returncode, 0, updated.stderr)
        read = run_cli(self.store, "plan", "read", "pipeline-retries")
        self.assertIn("Second draft.", read.stdout)


class TestPromptsLifecycle(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_create_list_and_show_dual_target_prompt(self) -> None:
        res = run_cli(
            self.store,
            "prompt",
            "new",
            "sentry-daily-triage",
            "--name",
            "Sentry Daily Triage",
            "--description",
            "Summarize new production error spikes from Sentry and flag regressions.",
            "--schedule",
            "0 8 * * 1-5",
            "--targets",
            "github-actions,claude-enterprise",
            "--repos",
            "app-backend,app-worker",
            "--safe-outputs",
            "write-digest,create-issue",
            "--tools",
            "sentry,logfire",
            "--text",
            "Inspect unresolved Sentry issues from the last 24h.\nIgnore known quirks in memories/gotchas/.",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        prompt_file = self.store / "prompts" / "sentry-daily-triage.md"
        self.assertTrue(prompt_file.is_file())

        # List filters by target and repo
        by_ce = run_cli(self.store, "prompts", "list", "--target", "claude-enterprise", "--json")
        self.assertEqual(by_ce.returncode, 0, by_ce.stderr)
        prompts = json.loads(by_ce.stdout)
        self.assertEqual(len(prompts), 1)
        self.assertIs(prompts[0]["staged"], True)
        self.assertEqual(prompts[0]["permissions"], "read-only")

        by_local = run_cli(self.store, "prompts", "list", "--target", "local", "--json")
        self.assertEqual(json.loads(by_local.stdout), [])

        # --body-only strips YAML frontmatter cleanly for Claude Enterprise or `claude -p`
        body_only = run_cli(self.store, "prompts", "show", "sentry-daily-triage", "--body-only")
        self.assertEqual(body_only.returncode, 0, body_only.stderr)
        self.assertNotIn("---", body_only.stdout)
        self.assertNotIn("safe_outputs", body_only.stdout)
        self.assertIn("Inspect unresolved Sentry issues", body_only.stdout)

    def test_prompt_rejects_invalid_target_or_safe_output(self) -> None:
        bad_target = run_cli(
            self.store,
            "prompt",
            "new",
            "bad-one",
            "--name",
            "Bad",
            "--description",
            "Invalid target",
            "--targets",
            "magic-cloud",
            "--text",
            "Do stuff.",
        )
        self.assertNotEqual(bad_target.returncode, 0)
        self.assertIn("Invalid target", bad_target.stderr)

        bad_output = run_cli(
            self.store,
            "prompt",
            "new",
            "bad-two",
            "--name",
            "Bad",
            "--description",
            "Invalid safe output",
            "--safe-outputs",
            "push-to-main",
            "--text",
            "Do stuff.",
        )
        self.assertNotEqual(bad_output.returncode, 0)
        self.assertIn("Invalid safe output", bad_output.stderr)


if __name__ == "__main__":
    unittest.main()
