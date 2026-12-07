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


class TestFrontmatterAndActors(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_register_and_list_actors(self) -> None:
        res = run_cli(
            self.store,
            "register",
            "mariano",
            "--type",
            "human",
            "--name",
            "Mariano Crimi",
            "--handle",
            "mcrimi",
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        res2 = run_cli(
            self.store,
            "register",
            "claude-code",
            "--type",
            "agent",
            "--name",
            "Claude Code",
            "--model",
            "claude-sonnet-4-6",
        )
        self.assertEqual(res2.returncode, 0, res2.stderr)

        listed = run_cli(self.store, "actors", "--json")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        actors = json.loads(listed.stdout)
        ids = {a["id"] for a in actors}
        self.assertEqual(ids, {"mariano", "claude-code"})

    def test_register_rejects_invalid_actor_type_and_duplicate_without_update(self) -> None:
        bad = run_cli(
            self.store,
            "register",
            "bot",
            "--type",
            "robot",
            "--name",
            "Bot",
        )
        self.assertNotEqual(bad.returncode, 0)

        first = run_cli(
            self.store,
            "register",
            "alice",
            "--type",
            "human",
            "--name",
            "Alice",
        )
        self.assertEqual(first.returncode, 0)

        dup = run_cli(
            self.store,
            "register",
            "alice",
            "--type",
            "human",
            "--name",
            "Alice 2",
        )
        self.assertNotEqual(dup.returncode, 0)

    def test_frontmatter_roundtrip_preserves_colons_lists_booleans_and_body_rules(self) -> None:
        sys.path.insert(0, str(ROOT))
        import commons  # noqa: E402

        meta = {
            "id": "20261207-ab12cd",
            "summary": "Note: avoid foo: bar in staging",
            "repos": ["app-backend", "app-sdk"],
            "staged": True,
            "aliases": [],
        }
        body = "Paragraph one.\n\n---\n\nParagraph two with `code`."
        rendered = commons.dump_frontmatter(meta, body)
        parsed_meta, parsed_body = commons.parse_frontmatter(rendered)

        self.assertEqual(parsed_meta["id"], meta["id"])
        self.assertEqual(parsed_meta["summary"], meta["summary"])
        self.assertEqual(parsed_meta["repos"], meta["repos"])
        self.assertIs(parsed_meta["staged"], True)
        self.assertEqual(parsed_meta["aliases"], [])
        self.assertEqual(parsed_body.strip(), body)


class TestMemoriesLifecycle(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name)
        run_cli(self.store, "register", "alice", "--type", "human", "--name", "Alice")
        run_cli(self.store, "register", "bob", "--type", "human", "--name", "Bob")
        run_cli(self.store, "register", "claude-code", "--type", "agent", "--name", "Claude Code")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_add_and_read_memory_record_creates_immutable_file(self) -> None:
        res = run_cli(
            self.store,
            "add",
            "gotchas/staging-migrations",
            "--source",
            "alice",
            "--recorder",
            "claude-code",
            "--kind",
            "statement",
            "--repos",
            "app-backend,app-worker",
            "--effective",
            "2026-12-07",
            "--review-after",
            "2027-03-07",
            "--ref",
            "PR #412",
            "--summary",
            "Staging DB migrations require ZERO_DOWNTIME=1",
            "--text",
            "Running migrations without ZERO_DOWNTIME=1 locks the jobs table.",
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        files = list((self.store / "memories" / "gotchas").glob("staging-migrations--*.md"))
        self.assertEqual(len(files), 1)

        read = run_cli(self.store, "read", "gotchas/staging-migrations")
        self.assertEqual(read.returncode, 0, read.stderr)
        self.assertIn("ZERO_DOWNTIME=1", read.stdout)
        self.assertIn("app-backend", read.stdout)

    def test_add_rejects_unregistered_actor_or_invalid_category(self) -> None:
        bad_actor = run_cli(
            self.store,
            "add",
            "decisions/use-postgres",
            "--source",
            "ghost",
            "--recorder",
            "claude-code",
            "--kind",
            "decision",
            "--summary",
            "Use Postgres",
            "--text",
            "Because ACID.",
        )
        self.assertNotEqual(bad_actor.returncode, 0)
        self.assertIn("Unknown source actor", bad_actor.stderr)

        bad_cat = run_cli(
            self.store,
            "add",
            "random/foo",
            "--source",
            "alice",
            "--recorder",
            "claude-code",
            "--kind",
            "statement",
            "--summary",
            "Bad category",
            "--text",
            "Nope.",
        )
        self.assertNotEqual(bad_cat.returncode, 0)
        self.assertIn("Invalid category", bad_cat.stderr)

    def test_add_existing_key_requires_supersedes_or_alternative_and_preserves_history(self) -> None:
        first = run_cli(
            self.store,
            "add",
            "decisions/queue-broker",
            "--source",
            "alice",
            "--recorder",
            "alice",
            "--kind",
            "decision",
            "--repos",
            "app-backend",
            "--effective",
            "2026-11-01",
            "--summary",
            "Use Redis for task queues",
            "--text",
            "We start with Redis.",
        )
        self.assertEqual(first.returncode, 0, first.stderr)
        first_id = first.stdout.strip().splitlines()[0].split()[-1]

        # Adding duplicate without --supersedes or --alternative fails
        conflict = run_cli(
            self.store,
            "add",
            "decisions/queue-broker",
            "--source",
            "bob",
            "--recorder",
            "bob",
            "--kind",
            "decision",
            "--summary",
            "Use Postgres LISTEN/NOTIFY",
            "--text",
            "Switched off Redis.",
        )
        self.assertNotEqual(conflict.returncode, 0)

        # Superseding requires --because
        missing_because = run_cli(
            self.store,
            "add",
            "decisions/queue-broker",
            "--source",
            "bob",
            "--recorder",
            "bob",
            "--kind",
            "decision",
            "--supersedes",
            first_id,
            "--summary",
            "Use Postgres queue",
            "--text",
            "Switched off Redis.",
        )
        self.assertNotEqual(missing_because.returncode, 0)

        # Proper supersede succeeds without overwriting first file
        second = run_cli(
            self.store,
            "add",
            "decisions/queue-broker",
            "--source",
            "bob",
            "--recorder",
            "bob",
            "--kind",
            "decision",
            "--repos",
            "app-backend",
            "--effective",
            "2026-12-07",
            "--supersedes",
            first_id,
            "--because",
            "Migrated to Postgres SKIP LOCKED in PR #501",
            "--summary",
            "Use Postgres SKIP LOCKED for task queues",
            "--text",
            "Redis was removed in PR #501.",
        )
        self.assertEqual(second.returncode, 0, second.stderr)

        files = list((self.store / "memories" / "decisions").glob("queue-broker--*.md"))
        self.assertEqual(len(files), 2)

        live = run_cli(self.store, "read", "decisions/queue-broker")
        self.assertEqual(live.returncode, 0, live.stderr)
        self.assertIn("SKIP LOCKED", live.stdout)
        self.assertNotIn("We start with Redis.", live.stdout)

        history = run_cli(self.store, "read", "decisions/queue-broker", "--history")
        self.assertEqual(history.returncode, 0, history.stderr)
        self.assertIn("We start with Redis.", history.stdout)
        self.assertIn("SKIP LOCKED", history.stdout)

    def test_alternative_creates_visible_conflict_and_retire_hides_topic_without_deleting(self) -> None:
        first = run_cli(
            self.store,
            "add",
            "conventions/retry-policy",
            "--source",
            "alice",
            "--recorder",
            "alice",
            "--kind",
            "decision",
            "--repos",
            "*",
            "--summary",
            "Max 3 retries with exponential backoff",
            "--text",
            "Always cap retries at 3.",
        )
        self.assertEqual(first.returncode, 0, first.stderr)
        first_id = first.stdout.strip().splitlines()[0].split()[-1]

        alt = run_cli(
            self.store,
            "add",
            "conventions/retry-policy",
            "--source",
            "bob",
            "--recorder",
            "bob",
            "--kind",
            "statement",
            "--repos",
            "*",
            "--alternative",
            first_id,
            "--summary",
            "Pipeline workers allow 5 retries",
            "--text",
            "Transient network blips need 5 retries.",
        )
        self.assertEqual(alt.returncode, 0, alt.stderr)

        read = run_cli(self.store, "read", "conventions/retry-policy")
        self.assertEqual(read.returncode, 0, read.stderr)
        self.assertIn("CONFLICT", read.stdout.upper())
        self.assertIn("cap retries at 3", read.stdout)
        self.assertIn("5 retries", read.stdout)

        retire = run_cli(
            self.store,
            "retire",
            "conventions/retry-policy",
            "--recorder",
            "alice",
            "--because",
            "Moved into per-repo CLAUDE.md",
        )
        self.assertEqual(retire.returncode, 0, retire.stderr)

        # Retired topic is excluded from default list, files are still preserved
        listed = run_cli(self.store, "list", "--json")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(json.loads(listed.stdout), [])

        files = list((self.store / "memories" / "conventions").glob("retry-policy--*.md"))
        self.assertEqual(len(files), 3)


if __name__ == "__main__":
    unittest.main()
