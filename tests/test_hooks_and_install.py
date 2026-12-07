import json
import os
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


class TestHooksAndInstaller(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name) / "commons-store"
        self.store.mkdir()
        run_cli(self.store, "register", "alice", "--type", "human", "--name", "Alice")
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
            "--summary",
            "Staging migrations need ZERO_DOWNTIME=1",
            "--text",
            "Always set ZERO_DOWNTIME=1 when migrating staging on app-backend.",
        )

        self.work_repo = Path(self.tmp.name) / "app-backend"
        self.work_repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=self.work_repo, check=True)
        subprocess.run(
            ["git", "remote", "add", "origin", "git@github.com:org/app-backend.git"],
            cwd=self.work_repo,
            check=True,
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_session_start_hook_outputs_repo_scoped_context(self) -> None:
        hook = ROOT / "hooks" / "session-start.sh"
        self.assertTrue(hook.is_file(), "hooks/session-start.sh missing")
        env = dict(os.environ, COMMONS_ROOT=str(self.store))
        payload = json.dumps({"cwd": str(self.work_repo)})
        res = subprocess.run(
            ["sh", str(hook)],
            input=payload,
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("scope: app-backend", res.stdout)
        self.assertIn("gotchas/staging-migrations", res.stdout)

    def test_prompt_recall_hook_recalls_matches_and_stays_silent_on_noise(self) -> None:
        hook = ROOT / "hooks" / "prompt-recall.sh"
        self.assertTrue(hook.is_file(), "hooks/prompt-recall.sh missing")
        env = dict(os.environ, COMMONS_ROOT=str(self.store))

        hit_payload = json.dumps(
            {"prompt": "How do we run staging migrations safely?", "cwd": str(self.work_repo)}
        )
        hit = subprocess.run(
            ["sh", str(hook)],
            input=hit_payload,
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )
        self.assertEqual(hit.returncode, 0, hit.stderr)
        self.assertIn("gotchas/staging-migrations", hit.stdout)

        miss_payload = json.dumps(
            {"prompt": "Rename this CSS class to primary-btn", "cwd": str(self.work_repo)}
        )
        miss = subprocess.run(
            ["sh", str(hook)],
            input=miss_payload,
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )
        self.assertEqual(miss.returncode, 0, miss.stderr)
        self.assertEqual(miss.stdout.strip(), "")

    def test_install_sh_links_skills_and_merges_hooks_idempotently(self) -> None:
        installer = ROOT / "install.sh"
        self.assertTrue(installer.is_file(), "install.sh missing")

        skills_target = Path(self.tmp.name) / "claude-skills"
        settings_file = Path(self.tmp.name) / "settings.json"
        settings_file.write_text(json.dumps({"theme": "dark", "hooks": {}}), encoding="utf-8")

        for _ in range(2):  # run twice to verify idempotency
            res = subprocess.run(
                [
                    "sh",
                    str(installer),
                    "--skills-dir",
                    str(skills_target),
                    "--hooks",
                    "--settings",
                    str(settings_file),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

        for skill_name in ("agentic-commons", "memorize", "capture-decision", "save-plan"):
            link = skills_target / skill_name
            self.assertTrue(link.is_symlink(), f"Expected symlink at {link}")
            self.assertTrue((link / "SKILL.md").is_file())

        merged = json.loads(settings_file.read_text(encoding="utf-8"))
        self.assertEqual(merged["theme"], "dark")
        self.assertEqual(len(merged["hooks"]["SessionStart"]), 1)
        self.assertEqual(len(merged["hooks"]["UserPromptSubmit"]), 1)
        self.assertEqual(len(merged["hooks"]["Stop"]), 1)

    def test_repo_root_passes_commons_check(self) -> None:
        res = run_cli(ROOT, "check", "--json")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        data = json.loads(res.stdout)
        self.assertTrue(data["ok"])
        self.assertGreaterEqual(data["counts"]["prompts"], 2)

    def test_demo_store_passes_check_and_renders_scoped_context(self) -> None:
        demo = ROOT / "examples" / "demo"
        chk = run_cli(demo, "check", "--json")
        self.assertEqual(chk.returncode, 0, chk.stderr + chk.stdout)
        data = json.loads(chk.stdout)
        self.assertTrue(data["ok"])
        self.assertGreaterEqual(data["counts"]["memories"], 3)
        self.assertGreaterEqual(data["counts"]["plans"], 1)
        self.assertGreaterEqual(data["counts"]["prompts"], 1)

        ctx = run_cli(demo, "context", "--repo", "acme-api")
        self.assertEqual(ctx.returncode, 0, ctx.stderr)
        self.assertIn("jwt-rotation", ctx.stdout)
        self.assertIn("gotchas/staging-migrations", ctx.stdout)
        self.assertNotIn("decisions/sdk-retry-jitter", ctx.stdout)


if __name__ == "__main__":
    unittest.main()
