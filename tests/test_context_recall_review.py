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


class TestContextRecallSearchReview(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name)
        run_cli(self.store, "register", "alice", "--type", "human", "--name", "Alice")
        run_cli(self.store, "register", "bob", "--type", "human", "--name", "Bob")
        run_cli(self.store, "register", "pr-miner", "--type", "job", "--name", "PR Miner")

        # Cross-repo convention
        run_cli(
            self.store,
            "add",
            "conventions/error-budget",
            "--source",
            "alice",
            "--recorder",
            "alice",
            "--kind",
            "decision",
            "--repos",
            "*",
            "--effective",
            "2026-10-01",
            "--summary",
            "All services emit structured JSON logs with request_id",
            "--text",
            "Every backend and worker must include request_id in structured logs.",
        )
        # Repo A gotcha (with review_after in the past relative to 2026-12-07)
        run_cli(
            self.store,
            "add",
            "gotchas/staging-migrations",
            "--source",
            "alice",
            "--recorder",
            "alice",
            "--kind",
            "statement",
            "--repos",
            "app-backend",
            "--effective",
            "2026-09-01",
            "--review-after",
            "2026-11-15",
            "--aliases",
            "django-migrations,db-lock",
            "--summary",
            "Staging migrations need ZERO_DOWNTIME=1 to avoid table lock",
            "--text",
            "Always run staging migrations with ZERO_DOWNTIME=1 on app-backend.",
        )
        # Repo B decision (should be hidden from Repo A scoped context)
        run_cli(
            self.store,
            "add",
            "decisions/sdk-retry-jitter",
            "--source",
            "bob",
            "--recorder",
            "bob",
            "--kind",
            "decision",
            "--repos",
            "app-sdk",
            "--effective",
            "2026-11-20",
            "--summary",
            "SDK uses decorrelated jitter on 429 responses",
            "--text",
            "The Python SDK retries 429 responses with decorrelated jitter.",
        )
        # Active plan for Repo A
        run_cli(
            self.store,
            "plan",
            "new",
            "jwt-rotation",
            "--title",
            "JWT rotation rollout",
            "--author",
            "bob",
            "--repos",
            "app-backend",
            "--branch",
            "feat/jwt-rotation",
            "--areas",
            "auth/,tokens/",
            "--summary",
            "Rotating short-lived JWTs in app-backend auth module",
            "--text",
            "Migrating opaque tokens to JWTs across app-backend.",
        )
        # Active plan for Repo B
        run_cli(
            self.store,
            "plan",
            "new",
            "sdk-v3-client",
            "--title",
            "SDK v3 async client",
            "--author",
            "alice",
            "--repos",
            "app-sdk",
            "--summary",
            "Async httpx transport for SDK v3",
            "--text",
            "Adding async client support.",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_parse_repo_from_remote_handles_ssh_and_https(self) -> None:
        sys.path.insert(0, str(ROOT))
        import commons  # noqa: E402

        self.assertEqual(
            commons.parse_repo_from_remote("git@github.com:acme/acme-api.git"),
            "acme-api",
        )
        self.assertEqual(
            commons.parse_repo_from_remote("https://github.com/acme/acme-sdk/"),
            "acme-sdk",
        )
        self.assertEqual(
            commons.parse_repo_from_remote("https://github.com/org/my-repo.git"),
            "my-repo",
        )

    def test_context_scopes_to_target_repo_and_summarizes_hidden_repos(self) -> None:
        res = run_cli(self.store, "context", "--repo", "app-backend", "--as-of", "2026-12-07")
        self.assertEqual(res.returncode, 0, res.stderr)
        out = res.stdout

        # Includes global + app-backend items
        self.assertIn("conventions/error-budget", out)
        self.assertIn("gotchas/staging-migrations", out)
        self.assertIn("jwt-rotation", out)
        self.assertIn("STALE", out)

        # Excludes app-sdk-only items from main sections, notes hidden count
        self.assertNotIn("decisions/sdk-retry-jitter", out)
        self.assertNotIn("sdk-v3-client", out)
        self.assertIn("Other repos not loaded", out)

    def test_context_auto_detects_repo_from_git_remote(self) -> None:
        with tempfile.TemporaryDirectory() as work_tmp:
            work = Path(work_tmp)
            subprocess.run(["git", "init", "-q"], cwd=work, check=True)
            subprocess.run(
                ["git", "remote", "add", "origin", "git@github.com:org/app-backend.git"],
                cwd=work,
                check=True,
            )
            res = run_cli(self.store, "context", "--cwd", str(work), "--as-of", "2026-12-07")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("scope: app-backend", res.stdout)
            self.assertIn("gotchas/staging-migrations", res.stdout)
            self.assertNotIn("decisions/sdk-retry-jitter", res.stdout)

    def test_recall_returns_relevant_scoped_matches_and_stays_silent_on_unrelated_text(self) -> None:
        hit = run_cli(
            self.store,
            "recall",
            "How do I run django migrations safely on staging without locking tables?",
            "--repo",
            "app-backend",
        )
        self.assertEqual(hit.returncode, 0, hit.stderr)
        self.assertIn("gotchas/staging-migrations", hit.stdout)
        self.assertIn("ZERO_DOWNTIME=1", hit.stdout)

        # Unrelated prompt produces empty output (zero wasted tokens)
        silent = run_cli(
            self.store,
            "recall",
            "Please rename this button color to light blue.",
            "--repo",
            "app-backend",
        )
        self.assertEqual(silent.returncode, 0, silent.stderr)
        self.assertEqual(silent.stdout.strip(), "")

        # Matches scoped to another repo are filtered out
        other_repo = run_cli(
            self.store,
            "recall",
            "How does SDK retry 429 jitter work?",
            "--repo",
            "app-backend",
        )
        self.assertEqual(other_repo.returncode, 0, other_repo.stderr)
        self.assertEqual(other_repo.stdout.strip(), "")

    def test_search_finds_memories_and_plans_across_repos(self) -> None:
        res = run_cli(self.store, "search", "decorrelated", "jitter", "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        results = json.loads(res.stdout)
        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0]["id_or_key"], "decisions/sdk-retry-jitter")

    def test_review_surfaces_conflicts_stale_memories_and_bot_inferences(self) -> None:
        # Add an automated inference memory (new topic) and an alternative conflict
        live_read = run_cli(self.store, "read", "conventions/error-budget", "--json")
        orig_id = json.loads(live_read.stdout)["records"][0]["meta"]["id"]

        run_cli(
            self.store,
            "add",
            "conventions/error-budget",
            "--source",
            "pr-miner",
            "--recorder",
            "pr-miner",
            "--kind",
            "inference",
            "--repos",
            "*",
            "--alternative",
            orig_id,
            "--summary",
            "PR #999 omitted request_id in cron jobs",
            "--text",
            "Observed cron jobs logging plain text without request_id.",
        )

        review = run_cli(self.store, "review", "--as-of", "2026-12-07", "--json")
        self.assertEqual(review.returncode, 0, review.stderr)
        data = json.loads(review.stdout)

        conflict_keys = {c["key"] for c in data["conflicts"]}
        stale_keys = {s["key"] for s in data["stale_memories"]}
        inference_keys = {b["key"] for b in data["bot_proposals"]}

        self.assertIn("conventions/error-budget", conflict_keys)
        self.assertIn("gotchas/staging-migrations", stale_keys)
        self.assertIn("conventions/error-budget", inference_keys)


if __name__ == "__main__":
    unittest.main()
