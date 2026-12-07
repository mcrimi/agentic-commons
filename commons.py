#!/usr/bin/env python3
"""agentic-commons: zero-dependency git-native CLI for shared team agent memory, plans, and prompts."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

ACTOR_TYPES = ("human", "agent", "job")
MEMORY_CATEGORIES = ("decisions", "gotchas", "conventions", "context")
EVIDENCE_KINDS = ("decision", "quote", "statement", "inference")
PLAN_STATUSES = ("active", "done", "abandoned")
PROMPT_TARGETS = ("github-actions", "claude-enterprise", "local")
PROMPT_PERMISSIONS = ("read-only", "read-write")
SAFE_OUTPUTS = ("none", "create-pull-request", "create-issue", "add-comment", "write-digest")

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TOKEN_RE = re.compile(r"[a-z0-9]+")

SECRET_PATTERNS = (
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b")),
    ("GitHub fine-grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("API secret key", re.compile(r"\bsk-[A-Za-z0-9]{24,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
)

STOP_WORDS = frozenset(
    {
        "the", "and", "for", "that", "this", "with", "from", "have", "are", "was",
        "were", "been", "being", "will", "would", "could", "should", "can", "may",
        "not", "but", "what", "when", "where", "which", "who", "how", "why", "all",
        "any", "each", "more", "most", "some", "such", "only", "own", "same", "than",
        "too", "very", "just", "into", "about", "after", "before", "over", "under",
        "between", "without", "please", "help", "need", "want", "make", "change",
        "update", "line", "file", "code", "use", "using", "our", "your", "their",
        "there", "here", "does", "did", "done", "get", "got", "set", "run",
    }
)

_YAML_SPECIAL_START = ("*", "&", "!", "%", "@", "`", "[", "]", "{", "}", "-", "?", ":", ",", "|", ">", "#", "'", '"')


class CommonsError(Exception):
    """User-facing CLI validation or lookup error."""


# ---------------------------------------------------------------------------
# Frontmatter parser / serializer (zero external dependencies)
# ---------------------------------------------------------------------------


def _parse_scalar(raw: str) -> Any:
    val = raw.strip()
    if val == "":
        return ""
    if val == "true":
        return True
    if val == "false":
        return False
    if val == "null":
        return None
    if val.startswith('"') and val.endswith('"') and len(val) >= 2:
        try:
            return json.loads(val)
        except json.JSONDecodeError:
            return val[1:-1]
    if val.startswith("'") and val.endswith("'") and len(val) >= 2:
        return val[1:-1].replace("''", "'")
    return val


def _split_inline_list(inner: str) -> List[Any]:
    items: List[Any] = []
    buf: List[str] = []
    in_quote: Optional[str] = None
    escape = False
    for ch in inner:
        if escape:
            buf.append(ch)
            escape = False
            continue
        if in_quote:
            buf.append(ch)
            if ch == "\\" and in_quote == '"':
                escape = True
            elif ch == in_quote:
                in_quote = None
            continue
        if ch in ('"', "'"):
            in_quote = ch
            buf.append(ch)
        elif ch == ",":
            token = "".join(buf).strip()
            if token:
                items.append(_parse_scalar(token))
            buf = []
        else:
            buf.append(ch)
    token = "".join(buf).strip()
    if token:
        items.append(_parse_scalar(token))
    return items


def parse_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    """Parse YAML-subset frontmatter delimited by leading/closing '---' lines."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise CommonsError("Document is missing opening '---' frontmatter delimiter.")

    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise CommonsError("Document is missing closing '---' frontmatter delimiter.")

    meta: Dict[str, Any] = {}
    fm_lines = lines[1:end_idx]
    i = 0
    while i < len(fm_lines):
        line = fm_lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if ":" not in line:
            raise CommonsError(f"Malformed frontmatter line: {line!r}")
        key, rest = line.split(":", 1)
        key = key.strip()
        rest_s = rest.strip()
        if rest_s == "":
            # Peek for indented block list
            block_items: List[Any] = []
            j = i + 1
            while j < len(fm_lines):
                nxt = fm_lines[j]
                nxt_s = nxt.strip()
                if not nxt_s:
                    j += 1
                    continue
                if nxt.startswith((" ", "\t")) and nxt_s.startswith("- "):
                    block_items.append(_parse_scalar(nxt_s[2:]))
                    j += 1
                elif nxt_s.startswith("- ") and not nxt.startswith(" "):
                    block_items.append(_parse_scalar(nxt_s[2:]))
                    j += 1
                else:
                    break
            if block_items:
                meta[key] = block_items
                i = j
                continue
            meta[key] = ""
        elif rest_s.startswith("[") and rest_s.endswith("]"):
            inner = rest_s[1:-1].strip()
            meta[key] = [] if not inner else _split_inline_list(inner)
        else:
            meta[key] = _parse_scalar(rest_s)
        i += 1

    body = "\n".join(lines[end_idx + 1 :])
    if body.startswith("\n"):
        body = body[1:]
    return meta, body


def _format_scalar(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if val is None:
        return "null"
    s = str(val)
    if (
        s == ""
        or s.lower() in ("true", "false", "null")
        or s != s.strip()
        or s.startswith(_YAML_SPECIAL_START)
        or any(ch in s for ch in (":", "#", "\n", "\r", '"', "'", "[", "]", "{", "}", ","))
    ):
        return json.dumps(s, ensure_ascii=False)
    return s


def dump_frontmatter(meta: Dict[str, Any], body: str) -> str:
    """Serialize metadata dict and Markdown body into frontmatter document."""
    out: List[str] = ["---"]
    for key, val in meta.items():
        if val is None:
            continue
        if isinstance(val, list):
            if not val:
                out.append(f"{key}: []")
            else:
                rendered = ", ".join(_format_scalar(v) for v in val)
                out.append(f"{key}: [{rendered}]")
        else:
            out.append(f"{key}: {_format_scalar(val)}")
    out.append("---")
    clean_body = body.strip("\n")
    if clean_body:
        out.append("")
        out.append(clean_body)
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Store helpers
# ---------------------------------------------------------------------------


def default_root() -> Path:
    env_root = os.environ.get("COMMONS_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()
    return Path(__file__).resolve().parent


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_today() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def validate_slug(value: str, label: str = "identifier") -> str:
    if not SLUG_RE.match(value):
        raise CommonsError(
            f"Invalid {label} {value!r}: use lowercase letters, digits, '.', '_' or '-'."
        )
    return value


def validate_date(value: str, label: str = "date") -> str:
    if not DATE_RE.match(value):
        raise CommonsError(f"Invalid {label} {value!r}: expected YYYY-MM-DD.")
    try:
        dt.date.fromisoformat(value)
    except ValueError as exc:
        raise CommonsError(f"Invalid {label} {value!r}: {exc}") from exc
    return value


def parse_csv_list(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def generate_record_id(existing_ids: set) -> str:
    prefix = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")
    for _ in range(32):
        candidate = f"{prefix}-{secrets.token_hex(3)}"
        if candidate not in existing_ids:
            return candidate
    raise CommonsError("Failed to generate unique record ID.")


def read_text_arg(text: Optional[str], file_path: Optional[str]) -> str:
    if text is not None and file_path is not None:
        raise CommonsError("Pass either --text or --file, not both.")
    if file_path is not None:
        p = Path(file_path)
        if not p.is_file():
            raise CommonsError(f"File not found: {file_path}")
        return p.read_text(encoding="utf-8")
    if text == "-":
        return sys.stdin.read()
    if text is not None:
        return text
    raise CommonsError("Body text is required: pass --text TEXT (or '-' for stdin) or --file PATH.")


# ---------------------------------------------------------------------------
# Actors
# ---------------------------------------------------------------------------


def load_actors(root: Path) -> Dict[str, Dict[str, Any]]:
    actors_dir = root / "actors"
    actors: Dict[str, Dict[str, Any]] = {}
    if not actors_dir.is_dir():
        return actors
    for path in sorted(actors_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise CommonsError(f"Invalid actor JSON in {path.name}: {exc}") from exc
        actor_id = data.get("id")
        if actor_id:
            actors[actor_id] = data
    return actors


def cmd_register(root: Path, args: argparse.Namespace) -> int:
    actor_id = validate_slug(args.actor_id, "actor ID")
    if args.type not in ACTOR_TYPES:
        raise CommonsError(
            f"Invalid actor type {args.type!r}: expected one of {', '.join(ACTOR_TYPES)}."
        )
    actors_dir = root / "actors"
    actors_dir.mkdir(parents=True, exist_ok=True)
    target = actors_dir / f"{actor_id}.json"
    if target.exists() and not args.update:
        raise CommonsError(f"Actor {actor_id!r} already exists (pass --update to modify).")

    payload: Dict[str, Any] = {
        "id": actor_id,
        "type": args.type,
        "name": args.name.strip(),
        "registered": utc_now_iso(),
    }
    if args.handle:
        payload["handle"] = args.handle.strip()
    if args.model:
        payload["model"] = args.model.strip()

    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Registered actor {actor_id} ({args.type})")
    return 0


def cmd_actors(root: Path, args: argparse.Namespace) -> int:
    actors = load_actors(root)
    ordered = [actors[k] for k in sorted(actors)]
    if args.json:
        print(json.dumps(ordered, indent=2, ensure_ascii=False))
        return 0
    if not ordered:
        print("No actors registered.")
        return 0
    for a in ordered:
        extras = []
        if a.get("handle"):
            extras.append(f"@{a['handle']}")
        if a.get("model"):
            extras.append(a["model"])
        extra_s = f" ({', '.join(extras)})" if extras else ""
        print(f"{a['id']:20s} [{a['type']:5s}] {a['name']}{extra_s}")
    return 0


# ---------------------------------------------------------------------------
# Memories
# ---------------------------------------------------------------------------


def parse_memory_key(raw_key: str) -> Tuple[str, str]:
    if "/" not in raw_key:
        raise CommonsError(
            f"Invalid memory key {raw_key!r}: expected <category>/<slug> "
            f"(categories: {', '.join(MEMORY_CATEGORIES)})."
        )
    category, slug = raw_key.split("/", 1)
    if category not in MEMORY_CATEGORIES:
        raise CommonsError(
            f"Invalid category {category!r}: expected one of {', '.join(MEMORY_CATEGORIES)}."
        )
    validate_slug(slug, "memory slug")
    return category, slug


def load_memory_records(root: Path) -> List[Dict[str, Any]]:
    memories_dir = root / "memories"
    records: List[Dict[str, Any]] = []
    if not memories_dir.is_dir():
        return records
    for path in sorted(memories_dir.rglob("*.md")):
        meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        records.append({"meta": meta, "body": body, "path": path})
    return records


def group_topics(records: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    by_key: Dict[str, List[Dict[str, Any]]] = {}
    for rec in records:
        key = rec["meta"].get("key", "")
        by_key.setdefault(key, []).append(rec)

    topics: Dict[str, Dict[str, Any]] = {}
    for key, recs in sorted(by_key.items()):
        ordered = sorted(recs, key=lambda r: (str(r["meta"].get("created", "")), str(r["meta"].get("id", ""))))
        superseded_ids = set()
        retired_ids = set()
        retirements: List[Dict[str, Any]] = []

        for r in ordered:
            m = r["meta"]
            sup = m.get("supersedes")
            if sup:
                if isinstance(sup, list):
                    superseded_ids.update(sup)
                else:
                    superseded_ids.add(str(sup))
            if m.get("record_type") == "retirement":
                retirements.append(r)
                ret = m.get("retires", [])
                if isinstance(ret, list):
                    retired_ids.update(str(x) for x in ret)
                elif ret:
                    retired_ids.add(str(ret))

        live = [
            r
            for r in ordered
            if r["meta"].get("record_type") != "retirement"
            and r["meta"].get("id") not in superseded_ids
            and r["meta"].get("id") not in retired_ids
        ]
        retired = len(live) == 0 and len(retirements) > 0
        retired_into = retirements[-1]["meta"].get("into") if retired else None
        category = key.split("/", 1)[0] if "/" in key else ""
        topics[key] = {
            "key": key,
            "category": category,
            "live": live,
            "history": ordered,
            "retired": retired,
            "retired_into": retired_into,
            "conflict": len(live) > 1,
        }
    return topics


def repo_matches(record_repos: List[str], target_repo: Optional[str]) -> bool:
    if not target_repo:
        return True
    if not record_repos or "*" in record_repos:
        return True
    return target_repo in record_repos


def cmd_add(root: Path, args: argparse.Namespace) -> int:
    category, slug = parse_memory_key(args.key)
    full_key = f"{category}/{slug}"

    if args.kind not in EVIDENCE_KINDS:
        raise CommonsError(
            f"Invalid evidence kind {args.kind!r}: expected one of {', '.join(EVIDENCE_KINDS)}."
        )

    actors = load_actors(root)
    if args.source not in actors:
        raise CommonsError(f"Unknown source actor {args.source!r}. Register it with 'commons register'.")
    if args.recorder not in actors:
        raise CommonsError(f"Unknown recorder actor {args.recorder!r}. Register it with 'commons register'.")

    if args.supersedes and args.alternative:
        raise CommonsError("Cannot combine --supersedes and --alternative on the same record.")
    if args.supersedes and not args.because:
        raise CommonsError("--supersedes requires --because explaining why the prior record changed.")

    effective = validate_date(args.effective, "effective date") if args.effective else utc_today()
    review_after = validate_date(args.review_after, "review-after date") if args.review_after else None

    repos = parse_csv_list(args.repos) if args.repos else ["*"]
    aliases = parse_csv_list(args.aliases)
    body = read_text_arg(args.text, args.file).strip()
    if not body:
        raise CommonsError("Memory body cannot be empty.")

    records = load_memory_records(root)
    existing_ids = {str(r["meta"].get("id", "")) for r in records}
    topics = group_topics(records)
    existing_topic = topics.get(full_key)
    live_ids = {str(r["meta"].get("id")) for r in existing_topic["live"]} if existing_topic else set()

    if live_ids and not args.supersedes and not args.alternative:
        ids_str = ", ".join(sorted(live_ids))
        raise CommonsError(
            f"Topic {full_key!r} already has live record(s) ({ids_str}). "
            "Use --supersedes <id> --because <reason> or --alternative <id>."
        )
    if args.supersedes and args.supersedes not in live_ids:
        raise CommonsError(f"Cannot supersede {args.supersedes!r}: not a live record for {full_key!r}.")
    if args.alternative and args.alternative not in live_ids:
        raise CommonsError(f"Cannot add alternative to {args.alternative!r}: not a live record for {full_key!r}.")

    # Human > Bot truth hierarchy: automated/inference records cannot supersede human decisions
    if args.supersedes and existing_topic:
        target_rec = next(
            (r for r in existing_topic["live"] if str(r["meta"].get("id")) == args.supersedes),
            None,
        )
        incoming_authoritative = (
            args.kind in ("decision", "quote", "statement") and actors[args.source].get("type") == "human"
        )
        if target_rec and _is_authoritative_human_record(target_rec, actors) and not incoming_authoritative:
            raise CommonsError(
                f"Automated/inference records cannot supersede human-authored record {args.supersedes!r}; "
                f"use --alternative {args.supersedes} to flag a conflict for human review."
            )

    rec_id = generate_record_id(existing_ids)
    meta: Dict[str, Any] = {
        "id": rec_id,
        "key": full_key,
        "summary": args.summary.strip(),
        "source": args.source,
        "recorder": args.recorder,
        "kind": args.kind,
        "repos": repos,
        "effective": effective,
        "created": utc_now_iso(),
    }
    if review_after:
        meta["review_after"] = review_after
    if args.ref:
        meta["ref"] = args.ref.strip()
    if aliases:
        meta["aliases"] = aliases
    if args.supersedes:
        meta["supersedes"] = args.supersedes
        meta["because"] = args.because.strip()
    if args.alternative:
        meta["alternative_to"] = args.alternative

    dest_dir = root / "memories" / category
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{slug}--{rec_id}.md"
    with dest.open("x", encoding="utf-8") as fh:
        fh.write(dump_frontmatter(meta, body))

    print(f"Added {full_key} {rec_id}")
    return 0


def _format_memory_record(rec: Dict[str, Any], status_label: Optional[str] = None) -> str:
    m = rec["meta"]
    header = f"## {m.get('key')} [{m.get('id')}]"
    if status_label:
        header += f" ({status_label})"
    lines = [header]
    if m.get("summary"):
        lines.append(f"Summary:   {m['summary']}")
    repos = m.get("repos") or ["*"]
    lines.append(
        f"Meta:      kind={m.get('kind', m.get('record_type', '?'))} | "
        f"source={m.get('source', '-')} | recorder={m.get('recorder', '-')} | "
        f"effective={m.get('effective', '-')} | repos={','.join(repos)}"
    )
    if m.get("review_after"):
        lines.append(f"Review by: {m['review_after']}")
    if m.get("ref"):
        lines.append(f"Ref:       {m['ref']}")
    if m.get("supersedes"):
        lines.append(f"Supersedes: {m['supersedes']} — {m.get('because', '')}")
    if m.get("alternative_to"):
        lines.append(f"Alternative to: {m['alternative_to']}")
    if m.get("retires"):
        into = f" (into {m['into']})" if m.get("into") else ""
        lines.append(f"Retires:   {', '.join(m['retires'])}{into} — {m.get('because', '')}")
    if rec["body"].strip():
        lines.append("")
        lines.append(rec["body"].strip())
    return "\n".join(lines)


def cmd_read(root: Path, args: argparse.Namespace) -> int:
    category, slug = parse_memory_key(args.key)
    full_key = f"{category}/{slug}"
    topics = group_topics(load_memory_records(root))
    topic = topics.get(full_key)
    if not topic:
        raise CommonsError(f"Topic not found: {full_key}")

    if args.json:
        target_recs = topic["history"] if args.history else topic["live"]
        payload = {
            "key": full_key,
            "retired": topic["retired"],
            "conflict": topic["conflict"],
            "records": [{"meta": r["meta"], "body": r["body"]} for r in target_recs],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    if args.history:
        live_ids = {r["meta"].get("id") for r in topic["live"]}
        blocks = []
        for r in topic["history"]:
            if r["meta"].get("record_type") == "retirement":
                label = "retired"
            elif r["meta"].get("id") in live_ids:
                label = "live"
            else:
                label = "superseded"
            blocks.append(_format_memory_record(r, label))
        print("\n\n".join(blocks))
        return 0

    if topic["retired"]:
        into = f" -> {topic['retired_into']}" if topic["retired_into"] else ""
        print(f"Topic {full_key} is RETIRED{into}. Use --history to inspect past revisions.")
        return 0

    if topic["conflict"]:
        print(f"CONFLICT: {full_key} has {len(topic['live'])} competing live records:\n")
    print("\n\n".join(_format_memory_record(r) for r in topic["live"]))
    return 0


def cmd_list(root: Path, args: argparse.Namespace) -> int:
    if args.category and args.category not in MEMORY_CATEGORIES:
        raise CommonsError(
            f"Invalid category {args.category!r}: expected one of {', '.join(MEMORY_CATEGORIES)}."
        )
    topics = group_topics(load_memory_records(root))
    rows: List[Dict[str, Any]] = []
    for key, topic in sorted(topics.items()):
        if args.category and topic["category"] != args.category:
            continue
        if topic["retired"] and not args.include_retired:
            continue
        if topic["live"]:
            matching = [r for r in topic["live"] if repo_matches(r["meta"].get("repos", []), args.repo)]
            if not matching:
                continue
            latest = matching[-1]["meta"]
            rows.append(
                {
                    "key": key,
                    "summary": latest.get("summary", ""),
                    "repos": latest.get("repos", ["*"]),
                    "effective": latest.get("effective", ""),
                    "kind": latest.get("kind", ""),
                    "conflict": topic["conflict"],
                    "retired": False,
                }
            )
        elif topic["retired"]:
            rows.append(
                {
                    "key": key,
                    "summary": f"Retired -> {topic['retired_into']}" if topic["retired_into"] else "Retired",
                    "repos": [],
                    "effective": "",
                    "kind": "retirement",
                    "conflict": False,
                    "retired": True,
                }
            )

    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0
    if not rows:
        print("No matching memories.")
        return 0
    for row in rows:
        flags = []
        if row["conflict"]:
            flags.append("CONFLICT")
        if row["retired"]:
            flags.append("RETIRED")
        flag_s = f" [{' '.join(flags)}]" if flags else ""
        repos_s = ",".join(row["repos"]) if row["repos"] else "-"
        print(f"{row['key']:36s} [{repos_s}] ({row['effective']}) {row['summary']}{flag_s}")
    return 0


def cmd_retire(root: Path, args: argparse.Namespace) -> int:
    category, slug = parse_memory_key(args.key)
    full_key = f"{category}/{slug}"

    actors = load_actors(root)
    if args.recorder not in actors:
        raise CommonsError(f"Unknown recorder actor {args.recorder!r}. Register it with 'commons register'.")
    if args.into:
        parse_memory_key(args.into)

    records = load_memory_records(root)
    existing_ids = {str(r["meta"].get("id", "")) for r in records}
    topics = group_topics(records)
    topic = topics.get(full_key)
    if not topic or not topic["live"]:
        raise CommonsError(f"No live records to retire for {full_key!r}.")

    has_human_live = any(_is_authoritative_human_record(r, actors) for r in topic["live"])
    if has_human_live and actors[args.recorder].get("type") != "human":
        raise CommonsError(
            f"Only a human actor can retire {full_key!r} while it has human-authored live records."
        )

    live_ids = [str(r["meta"]["id"]) for r in topic["live"]]
    rec_id = generate_record_id(existing_ids)
    meta: Dict[str, Any] = {
        "id": rec_id,
        "key": full_key,
        "record_type": "retirement",
        "retires": live_ids,
        "recorder": args.recorder,
        "because": args.because.strip(),
        "created": utc_now_iso(),
    }
    if args.into:
        meta["into"] = args.into
    if args.ref:
        meta["ref"] = args.ref.strip()

    dest_dir = root / "memories" / category
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{slug}--{rec_id}.md"
    with dest.open("x", encoding="utf-8") as fh:
        fh.write(dump_frontmatter(meta, f"Retired {full_key}: {args.because.strip()}"))

    print(f"Retired {full_key} ({', '.join(live_ids)})")
    return 0


# ---------------------------------------------------------------------------
# Plans
# ---------------------------------------------------------------------------


def load_plans(root: Path, include_archived: bool = False) -> List[Dict[str, Any]]:
    plans: List[Dict[str, Any]] = []
    buckets = [("active", root / "plans" / "active")]
    if include_archived:
        buckets.append(("archive", root / "plans" / "archive"))
    for bucket, folder in buckets:
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
            plans.append({"meta": meta, "body": body, "path": path, "bucket": bucket})
    return plans


def _find_plan(root: Path, slug: str) -> Optional[Dict[str, Any]]:
    validate_slug(slug, "plan slug")
    for bucket in ("active", "archive"):
        path = root / "plans" / bucket / f"{slug}.md"
        if path.is_file():
            meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
            return {"meta": meta, "body": body, "path": path, "bucket": bucket}
    return None


def cmd_plan_new(root: Path, args: argparse.Namespace) -> int:
    slug = validate_slug(args.slug, "plan slug")
    actors = load_actors(root)
    if args.author not in actors:
        raise CommonsError(f"Unknown author actor {args.author!r}. Register it with 'commons register'.")

    active_dir = root / "plans" / "active"
    dest = active_dir / f"{slug}.md"
    now = utc_now_iso()
    created = now
    if dest.exists():
        if not args.update:
            raise CommonsError(f"Active plan {slug!r} already exists (pass --update to modify).")
        old_meta, _ = parse_frontmatter(dest.read_text(encoding="utf-8"))
        created = str(old_meta.get("created") or now)

    repos = parse_csv_list(args.repos) if args.repos else ["*"]
    areas = parse_csv_list(args.areas)
    body = read_text_arg(args.text, args.file).strip()
    if not body:
        raise CommonsError("Plan body cannot be empty.")

    meta: Dict[str, Any] = {
        "slug": slug,
        "title": args.title.strip(),
        "author": args.author,
        "status": "active",
        "repos": repos,
        "summary": args.summary.strip(),
        "created": created,
        "updated": now,
    }
    if args.branch:
        meta["branch"] = args.branch.strip()
    if areas:
        meta["areas"] = areas

    active_dir.mkdir(parents=True, exist_ok=True)
    dest.write_text(dump_frontmatter(meta, body), encoding="utf-8")
    verb = "Updated" if args.update else "Created"
    print(f"{verb} plan {slug}")
    return 0


def cmd_plan_list(root: Path, args: argparse.Namespace) -> int:
    plans = load_plans(root, include_archived=args.include_archived)
    rows: List[Dict[str, Any]] = []
    for p in plans:
        m = p["meta"]
        if not repo_matches(m.get("repos", []), args.repo):
            continue
        rows.append(
            {
                "slug": m.get("slug", p["path"].stem),
                "title": m.get("title", ""),
                "author": m.get("author", ""),
                "status": m.get("status", p["bucket"]),
                "repos": m.get("repos", ["*"]),
                "branch": m.get("branch", ""),
                "areas": m.get("areas", []),
                "summary": m.get("summary", ""),
                "updated": m.get("updated", ""),
            }
        )

    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0
    if not rows:
        print("No matching plans.")
        return 0
    for row in rows:
        repos_s = ",".join(row["repos"])
        branch_s = f" branch={row['branch']}" if row["branch"] else ""
        print(
            f"{row['slug']:28s} [{row['status']:9s}] [{repos_s}] "
            f"@{row['author']}{branch_s} — {row['summary']}"
        )
    return 0


def cmd_plan_read(root: Path, args: argparse.Namespace) -> int:
    plan = _find_plan(root, args.slug)
    if not plan:
        raise CommonsError(f"Plan not found: {args.slug}")
    if args.json:
        print(json.dumps({"meta": plan["meta"], "body": plan["body"]}, indent=2, ensure_ascii=False))
        return 0
    m = plan["meta"]
    lines = [
        f"## Plan: {m.get('title', m.get('slug'))} ({m.get('status', '?')})",
        f"Slug:    {m.get('slug')}",
        f"Author:  {m.get('author')}",
        f"Repos:   {', '.join(m.get('repos', ['*']))}",
    ]
    if m.get("branch"):
        lines.append(f"Branch:  {m['branch']}")
    if m.get("areas"):
        lines.append(f"Areas:   {', '.join(m['areas'])}")
    lines.append(f"Summary: {m.get('summary', '')}")
    lines.append(f"Updated: {m.get('updated', '')}")
    if m.get("closed"):
        lines.append(f"Closed:  {m['closed']}")
    if plan["body"].strip():
        lines.append("")
        lines.append(plan["body"].strip())
    print("\n".join(lines))
    return 0


def cmd_plan_close(root: Path, args: argparse.Namespace) -> int:
    slug = validate_slug(args.slug, "plan slug")
    if args.status not in ("done", "abandoned"):
        raise CommonsError(f"Invalid closing status {args.status!r}: expected 'done' or 'abandoned'.")
    src = root / "plans" / "active" / f"{slug}.md"
    if not src.is_file():
        raise CommonsError(f"Active plan not found: {slug}")

    meta, body = parse_frontmatter(src.read_text(encoding="utf-8"))
    now = utc_now_iso()
    meta["status"] = args.status
    meta["updated"] = now
    meta["closed"] = utc_today()

    clean_body = body.strip()
    if args.note:
        clean_body = f"{clean_body}\n\n## Closing Note ({meta['closed']})\n{args.note.strip()}".strip()

    archive_dir = root / "plans" / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    dest = archive_dir / f"{slug}.md"
    dest.write_text(dump_frontmatter(meta, clean_body), encoding="utf-8")
    src.unlink()
    print(f"Closed plan {slug} ({args.status}) -> plans/archive/{slug}.md")
    return 0


# ---------------------------------------------------------------------------
# Prompts (gh-aw-style Markdown + YAML frontmatter)
# ---------------------------------------------------------------------------


def parse_bool_flag(raw: str, label: str = "boolean") -> bool:
    low = raw.strip().lower()
    if low in ("true", "1", "yes"):
        return True
    if low in ("false", "0", "no"):
        return False
    raise CommonsError(f"Invalid {label} {raw!r}: expected true or false.")


def load_prompts(root: Path) -> List[Dict[str, Any]]:
    prompts_dir = root / "prompts"
    items: List[Dict[str, Any]] = []
    if not prompts_dir.is_dir():
        return items
    for path in sorted(prompts_dir.glob("*.md")):
        meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
        items.append({"slug": path.stem, "meta": meta, "body": body, "path": path})
    return items


def cmd_prompt_new(root: Path, args: argparse.Namespace) -> int:
    slug = validate_slug(args.slug, "prompt slug")
    targets = parse_csv_list(args.targets) if args.targets else ["github-actions", "claude-enterprise"]
    for t in targets:
        if t not in PROMPT_TARGETS:
            raise CommonsError(
                f"Invalid target {t!r}: expected one of {', '.join(PROMPT_TARGETS)}."
            )

    if args.permissions not in PROMPT_PERMISSIONS:
        raise CommonsError(
            f"Invalid permissions {args.permissions!r}: expected one of {', '.join(PROMPT_PERMISSIONS)}."
        )
    if "github-actions" in targets and args.permissions != "read-only":
        raise CommonsError(
            "Prompts targeting 'github-actions' must declare permissions: read-only "
            "(use safe_outputs for gated writes)."
        )

    safe_outputs = parse_csv_list(args.safe_outputs) if args.safe_outputs else ["none"]
    for so in safe_outputs:
        if so not in SAFE_OUTPUTS:
            raise CommonsError(
                f"Invalid safe output {so!r}: expected one of {', '.join(SAFE_OUTPUTS)}."
            )

    staged = parse_bool_flag(args.staged, "staged")
    repos = parse_csv_list(args.repos) if args.repos else ["*"]
    tools = parse_csv_list(args.tools)
    body = read_text_arg(args.text, args.file).strip()
    if not body:
        raise CommonsError("Prompt body cannot be empty.")

    prompts_dir = root / "prompts"
    dest = prompts_dir / f"{slug}.md"
    if dest.exists() and not args.update:
        raise CommonsError(f"Prompt {slug!r} already exists (pass --update to overwrite).")

    meta: Dict[str, Any] = {
        "name": args.name.strip(),
        "description": args.description.strip(),
        "schedule": args.schedule.strip(),
        "targets": targets,
        "repos": repos,
        "permissions": args.permissions,
        "safe_outputs": safe_outputs,
        "staged": staged,
    }
    if tools:
        meta["tools"] = tools

    prompts_dir.mkdir(parents=True, exist_ok=True)
    dest.write_text(dump_frontmatter(meta, body), encoding="utf-8")
    verb = "Updated" if args.update else "Created"
    print(f"{verb} prompt {slug}")
    return 0


def cmd_prompt_list(root: Path, args: argparse.Namespace) -> int:
    if args.target and args.target not in PROMPT_TARGETS:
        raise CommonsError(
            f"Invalid target {args.target!r}: expected one of {', '.join(PROMPT_TARGETS)}."
        )
    items = load_prompts(root)
    rows: List[Dict[str, Any]] = []
    for item in items:
        m = item["meta"]
        targets = m.get("targets", [])
        if args.target and args.target not in targets:
            continue
        if not repo_matches(m.get("repos", []), args.repo):
            continue
        rows.append(
            {
                "slug": item["slug"],
                "name": m.get("name", item["slug"]),
                "description": m.get("description", ""),
                "schedule": m.get("schedule", "manual"),
                "targets": targets,
                "repos": m.get("repos", ["*"]),
                "permissions": m.get("permissions", "read-only"),
                "safe_outputs": m.get("safe_outputs", []),
                "staged": bool(m.get("staged", True)),
                "tools": m.get("tools", []),
            }
        )

    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0
    if not rows:
        print("No matching prompts.")
        return 0
    for row in rows:
        staged_s = " [STAGED]" if row["staged"] else ""
        targets_s = ",".join(row["targets"])
        print(
            f"{row['slug']:28s} [{row['schedule']}] ({targets_s}) "
            f"{row['description']}{staged_s}"
        )
    return 0


def cmd_prompt_show(root: Path, args: argparse.Namespace) -> int:
    slug = validate_slug(args.slug, "prompt slug")
    path = root / "prompts" / f"{slug}.md"
    if not path.is_file():
        raise CommonsError(f"Prompt not found: {slug}")
    meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    if args.json:
        print(json.dumps({"slug": slug, "meta": meta, "body": body}, indent=2, ensure_ascii=False))
        return 0
    if args.body_only:
        print(body.strip())
        return 0
    lines = [
        f"## Prompt: {meta.get('name', slug)} ({slug})",
        f"Description:  {meta.get('description', '')}",
        f"Schedule:     {meta.get('schedule', 'manual')}",
        f"Targets:      {', '.join(meta.get('targets', []))}",
        f"Repos:        {', '.join(meta.get('repos', ['*']))}",
        f"Permissions:  {meta.get('permissions', 'read-only')}",
        f"Safe outputs: {', '.join(meta.get('safe_outputs', ['none']))}",
        f"Staged:       {meta.get('staged', True)}",
    ]
    if meta.get("tools"):
        lines.append(f"Tools:        {', '.join(meta['tools'])}")
    lines.append("")
    lines.append(body.strip())
    print("\n".join(lines))
    return 0


# ---------------------------------------------------------------------------
# Repo auto-detection, Context, Search, Recall, Review
# ---------------------------------------------------------------------------


def parse_repo_from_remote(url: str) -> Optional[str]:
    raw = url.strip().rstrip("/")
    if not raw:
        return None
    if raw.endswith(".git"):
        raw = raw[:-4]
    tail = raw.rsplit("/", 1)[-1]
    if ":" in tail:
        tail = tail.rsplit(":", 1)[-1]
    name = tail.strip()
    return name or None


def detect_repo_name(cwd: Optional[str] = None) -> Optional[str]:
    workdir = Path(cwd).expanduser().resolve() if cwd else Path.cwd()
    if not workdir.is_dir():
        return None
    try:
        res = subprocess.run(
            ["git", "-C", str(workdir), "remote", "get-url", "origin"],
            text=True,
            capture_output=True,
            timeout=2,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            parsed = parse_repo_from_remote(res.stdout)
            if parsed:
                return parsed
        top = subprocess.run(
            ["git", "-C", str(workdir), "rev-parse", "--show-toplevel"],
            text=True,
            capture_output=True,
            timeout=2,
            check=False,
        )
        if top.returncode == 0 and top.stdout.strip():
            return Path(top.stdout.strip()).name
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def _resolve_scope_repo(args: argparse.Namespace) -> Optional[str]:
    if getattr(args, "all", False):
        return None
    if getattr(args, "repo", None):
        return args.repo.strip()
    return detect_repo_name(getattr(args, "cwd", None))


def _is_stale_date(review_after: Optional[str], as_of: str) -> bool:
    if not review_after or not DATE_RE.match(str(review_after)):
        return False
    return str(review_after) < as_of


def _tokenize(text: str, drop_stopwords: bool = False) -> Set[str]:
    tokens = set(TOKEN_RE.findall(text.lower()))
    if drop_stopwords:
        return {t for t in tokens if len(t) >= 3 and t not in STOP_WORDS}
    return {t for t in tokens if len(t) >= 2}


def _collect_searchable_items(root: Path, scope_repo: Optional[str]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    topics = group_topics(load_memory_records(root))
    for key, topic in sorted(topics.items()):
        if not topic["live"]:
            continue
        matching = [r for r in topic["live"] if repo_matches(r["meta"].get("repos", []), scope_repo)]
        if not matching:
            continue
        latest = matching[-1]
        m = latest["meta"]
        aliases = m.get("aliases", [])
        if isinstance(aliases, str):
            aliases = [aliases]
        items.append(
            {
                "item_type": "memory",
                "id_or_key": key,
                "category": topic["category"],
                "title": m.get("summary", ""),
                "repos": m.get("repos", ["*"]),
                "effective": m.get("effective", ""),
                "key_tokens": _tokenize(f"{key} {' '.join(aliases)}"),
                "summary_tokens": _tokenize(str(m.get("summary", ""))),
                "body_tokens": _tokenize(latest["body"]),
                "body": latest["body"].strip(),
                "conflict": topic["conflict"],
            }
        )

    for p in load_plans(root, include_archived=False):
        m = p["meta"]
        if not repo_matches(m.get("repos", []), scope_repo):
            continue
        slug = str(m.get("slug", p["path"].stem))
        areas = m.get("areas", [])
        items.append(
            {
                "item_type": "plan",
                "id_or_key": f"plans/{slug}",
                "category": "plans",
                "title": m.get("summary", "") or m.get("title", ""),
                "repos": m.get("repos", ["*"]),
                "effective": str(m.get("updated", ""))[:10],
                "key_tokens": _tokenize(f"{slug} {m.get('title', '')} {' '.join(areas)}"),
                "summary_tokens": _tokenize(str(m.get("summary", ""))),
                "body_tokens": _tokenize(p["body"]),
                "body": p["body"].strip(),
                "conflict": False,
            }
        )
    return items


def _score_searchable(item: Dict[str, Any], query_tokens: Set[str]) -> Tuple[int, int]:
    if not query_tokens:
        return 0, 0
    key_hits = query_tokens & item["key_tokens"]
    sum_hits = query_tokens & item["summary_tokens"]
    body_hits = query_tokens & item["body_tokens"]
    distinct_hits = len(key_hits | sum_hits | body_hits)
    score = len(key_hits) * 3 + len(sum_hits) * 2 + len(body_hits)
    return score, distinct_hits


def cmd_context(root: Path, args: argparse.Namespace) -> int:
    as_of = validate_date(args.as_of, "as-of date") if args.as_of else utc_today()
    scope_repo = _resolve_scope_repo(args)
    scope_label = f"{scope_repo} + global (*)" if scope_repo else "all repos"

    topics = group_topics(load_memory_records(root))
    all_active_plans = load_plans(root, include_archived=False)
    all_prompts = load_prompts(root)

    scoped_plans = [p for p in all_active_plans if repo_matches(p["meta"].get("repos", []), scope_repo)]
    hidden_plans = len(all_active_plans) - len(scoped_plans)

    high_priority: List[str] = []
    index_lines: List[str] = []
    hidden_memories = 0

    for key, topic in sorted(topics.items()):
        if not topic["live"]:
            continue
        matching = [r for r in topic["live"] if repo_matches(r["meta"].get("repos", []), scope_repo)]
        if not matching:
            hidden_memories += 1
            continue
        latest = matching[-1]["meta"]
        flags = []
        if topic["conflict"]:
            flags.append("CONFLICT")
        if _is_stale_date(latest.get("review_after"), as_of):
            flags.append("STALE")
        flag_s = f" [{' '.join(flags)}]" if flags else ""
        repos_s = ",".join(latest.get("repos", ["*"]))
        line = f"- `{key}` ({latest.get('effective', '-')}, {repos_s}): {latest.get('summary', '')}{flag_s}"
        if topic["category"] in ("conventions", "gotchas"):
            high_priority.append(line)
        else:
            index_lines.append(line)

    scoped_prompts = [p for p in all_prompts if repo_matches(p["meta"].get("repos", []), scope_repo)]

    out: List[str] = [f"# Agentic Commons Brief (scope: {scope_label})"]
    out.append(
        "_Boundary: repo-local mechanics live in per-repo CLAUDE.md; cross-repo decisions, "
        "gotchas, active plans, and shared prompts live here._"
    )

    out.append("")
    out.append("## Active Plans (In-Flight)")
    if scoped_plans:
        for p in scoped_plans:
            m = p["meta"]
            branch_s = f" | branch `{m['branch']}`" if m.get("branch") else ""
            areas_s = f" | areas: {', '.join(m['areas'])}" if m.get("areas") else ""
            out.append(
                f"- `{m.get('slug')}` (@{m.get('author')}, {','.join(m.get('repos', ['*']))}"
                f"{branch_s}{areas_s}): {m.get('summary', '')}"
            )
    else:
        out.append("- None active in this scope.")

    out.append("")
    out.append("## Conventions & Gotchas")
    if high_priority:
        out.extend(high_priority)
    else:
        out.append("- None recorded in this scope.")

    out.append("")
    out.append("## Decisions & Context Index (use `commons read <key>` for details)")
    if index_lines:
        out.extend(index_lines)
    else:
        out.append("- None recorded in this scope.")

    if scoped_prompts:
        out.append("")
        out.append("## Shared Prompts")
        for pr in scoped_prompts:
            m = pr["meta"]
            out.append(f"- `{pr['slug']}` [{m.get('schedule', 'manual')}]: {m.get('description', '')}")

    if scope_repo and (hidden_memories > 0 or hidden_plans > 0):
        out.append("")
        out.append(
            f"Other repos not loaded: {hidden_memories} memories, {hidden_plans} active plans "
            "(run `commons context --all` or `commons search <words>` to inspect)."
        )

    print("\n".join(out))
    return 0


def cmd_search(root: Path, args: argparse.Namespace) -> int:
    if args.category and args.category not in MEMORY_CATEGORIES and args.category != "plans":
        raise CommonsError(
            f"Invalid category {args.category!r}: expected one of {', '.join(MEMORY_CATEGORIES)}, plans."
        )
    query_text = " ".join(args.words)
    query_tokens = _tokenize(query_text, drop_stopwords=False)
    items = _collect_searchable_items(root, args.repo)

    scored: List[Tuple[int, int, Dict[str, Any]]] = []
    for item in items:
        if args.category and item["category"] != args.category:
            continue
        score, distinct = _score_searchable(item, query_tokens)
        if score > 0:
            scored.append((score, distinct, item))

    scored.sort(key=lambda x: (-x[0], -x[1], x[2]["id_or_key"]))
    top = scored[: args.limit]

    if args.json:
        payload = [
            {
                "item_type": it["item_type"],
                "id_or_key": it["id_or_key"],
                "title": it["title"],
                "repos": it["repos"],
                "effective": it["effective"],
                "score": sc,
            }
            for sc, _, it in top
        ]
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    if not top:
        print("No matches found.")
        return 0
    for sc, _, it in top:
        repos_s = ",".join(it["repos"])
        print(f"[{sc:2d}] {it['id_or_key']:36s} [{repos_s}] {it['title']}")
    return 0


def cmd_recall(root: Path, args: argparse.Namespace) -> int:
    scope_repo = _resolve_scope_repo(args)
    query_text = " ".join(args.text)
    query_tokens = _tokenize(query_text, drop_stopwords=True)
    if not query_tokens:
        return 0

    items = _collect_searchable_items(root, scope_repo)
    matches: List[Tuple[int, int, Dict[str, Any]]] = []
    for item in items:
        score, distinct = _score_searchable(item, query_tokens)
        key_hit = bool(query_tokens & item["key_tokens"])
        # Strict noise gate: require >=2 distinct hits OR an explicit key/alias match (score >= 3)
        if distinct >= 2 or (key_hit and score >= 3):
            matches.append((score, distinct, item))

    if not matches:
        return 0

    matches.sort(key=lambda x: (-x[0], -x[1], x[2]["id_or_key"]))
    selected = matches[: args.limit]

    out: List[str] = ["[agentic-commons recall]"]
    for _, _, it in selected:
        snippet = it["body"].replace("\n", " ").strip()
        if len(snippet) > 280:
            snippet = snippet[:277].rstrip() + "..."
        out.append(f"- {it['id_or_key']} ({','.join(it['repos'])}): {it['title']}")
        if snippet:
            out.append(f"  {snippet}")
    print("\n".join(out))
    return 0


def _is_authoritative_human_record(rec: Dict[str, Any], actors: Dict[str, Dict[str, Any]]) -> bool:
    m = rec["meta"]
    kind = m.get("kind")
    source_id = m.get("source")
    source_actor = actors.get(str(source_id), {})
    return kind in ("decision", "quote", "statement") and source_actor.get("type") == "human"


def cmd_review(root: Path, args: argparse.Namespace) -> int:
    as_of = validate_date(args.as_of, "as-of date") if args.as_of else utc_today()
    as_of_date = dt.date.fromisoformat(as_of)
    actors = load_actors(root)
    topics = group_topics(load_memory_records(root))
    active_plans = load_plans(root, include_archived=False)

    conflicts: List[Dict[str, Any]] = []
    stale_memories: List[Dict[str, Any]] = []
    bot_proposals: List[Dict[str, Any]] = []
    stale_plans: List[Dict[str, Any]] = []

    for key, topic in sorted(topics.items()):
        if not topic["live"]:
            continue
        if topic["conflict"]:
            conflicts.append(
                {
                    "key": key,
                    "live_ids": [r["meta"].get("id") for r in topic["live"]],
                }
            )
        for rec in topic["live"]:
            m = rec["meta"]
            if _is_stale_date(m.get("review_after"), as_of):
                stale_memories.append(
                    {
                        "key": key,
                        "id": m.get("id"),
                        "review_after": m.get("review_after"),
                        "summary": m.get("summary", ""),
                    }
                )
            if not _is_authoritative_human_record(rec, actors):
                bot_proposals.append(
                    {
                        "key": key,
                        "id": m.get("id"),
                        "source": m.get("source"),
                        "kind": m.get("kind"),
                        "summary": m.get("summary", ""),
                    }
                )

    for plan in active_plans:
        m = plan["meta"]
        updated_str = str(m.get("updated", ""))[:10]
        if DATE_RE.match(updated_str):
            age_days = (as_of_date - dt.date.fromisoformat(updated_str)).days
            if age_days > args.stale_plan_days:
                stale_plans.append(
                    {
                        "slug": m.get("slug", plan["path"].stem),
                        "author": m.get("author", ""),
                        "updated": updated_str,
                        "age_days": age_days,
                    }
                )

    report = {
        "as_of": as_of,
        "conflicts": conflicts,
        "stale_memories": stale_memories,
        "stale_plans": stale_plans,
        "bot_proposals": bot_proposals,
    }
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    lines = [f"# Agentic Commons Review (as of {as_of})"]
    if not (conflicts or stale_memories or stale_plans or bot_proposals):
        lines.append("All clear: no conflicts, stale records, or unreviewed bot proposals.")
        print("\n".join(lines))
        return 0

    if conflicts:
        lines.append("\n## Conflicts (multiple live records)")
        for c in conflicts:
            lines.append(f"- `{c['key']}`: {', '.join(c['live_ids'])}")
    if stale_memories:
        lines.append("\n## Stale Memories (past review_after)")
        for s in stale_memories:
            lines.append(f"- `{s['key']}` [{s['id']}] (due {s['review_after']}): {s['summary']}")
    if stale_plans:
        lines.append(f"\n## Stale Active Plans (>{args.stale_plan_days}d since update)")
        for sp in stale_plans:
            lines.append(f"- `{sp['slug']}` (@{sp['author']}, updated {sp['updated']}, {sp['age_days']}d ago)")
    if bot_proposals:
        lines.append("\n## Bot / Inference Proposals (awaiting human promotion or retirement)")
        for b in bot_proposals:
            lines.append(f"- `{b['key']}` [{b['id']}] ({b['kind']} by {b['source']}): {b['summary']}")

    print("\n".join(lines))
    return 0


# ---------------------------------------------------------------------------
# Repository Integrity Check (`commons check`)
# ---------------------------------------------------------------------------


def scan_for_secrets(text: str) -> List[str]:
    hits: List[str] = []
    for label, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            hits.append(label)
    return hits


def validate_store(root: Path) -> Tuple[List[str], Dict[str, int]]:
    errors: List[str] = []
    counts = {"actors": 0, "memories": 0, "plans": 0, "prompts": 0}

    # 1. Validate actors/
    actors: Dict[str, Dict[str, Any]] = {}
    actors_dir = root / "actors"
    if actors_dir.is_dir():
        for path in sorted(actors_dir.glob("*.json")):
            rel = path.relative_to(root)
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"{rel}: invalid JSON ({exc})")
                continue
            actor_id = data.get("id")
            if not actor_id or not SLUG_RE.match(str(actor_id)):
                errors.append(f"{rel}: missing or invalid actor 'id'")
                continue
            if path.stem != actor_id:
                errors.append(f"{rel}: filename stem {path.stem!r} does not match id {actor_id!r}")
            if data.get("type") not in ACTOR_TYPES:
                errors.append(f"{rel}: invalid actor type {data.get('type')!r}")
            if not data.get("name"):
                errors.append(f"{rel}: missing actor 'name'")
            actors[str(actor_id)] = data
            counts["actors"] += 1

    # 2. Validate memories/
    memories_dir = root / "memories"
    parsed_memories: List[Dict[str, Any]] = []
    seen_ids: Dict[str, Path] = {}
    if memories_dir.is_dir():
        for path in sorted(memories_dir.rglob("*.md")):
            rel = path.relative_to(root)
            raw = path.read_text(encoding="utf-8")
            for secret_label in scan_for_secrets(raw):
                errors.append(f"{rel}: potential secret detected ({secret_label})")
            try:
                meta, body = parse_frontmatter(raw)
            except CommonsError as exc:
                errors.append(f"{rel}: {exc}")
                continue
            counts["memories"] += 1
            rec_id = str(meta.get("id", ""))
            key = str(meta.get("key", ""))
            if not rec_id:
                errors.append(f"{rel}: missing 'id'")
            elif rec_id in seen_ids:
                errors.append(f"{rel}: duplicate record id {rec_id!r} (already in {seen_ids[rec_id].relative_to(root)})")
            else:
                seen_ids[rec_id] = path

            try:
                cat, slug = parse_memory_key(key)
            except CommonsError as exc:
                errors.append(f"{rel}: {exc}")
                cat, slug = "", ""

            if cat and path.parent.name != cat:
                errors.append(f"{rel}: parent directory {path.parent.name!r} does not match category {cat!r}")
            expected_name = f"{slug}--{rec_id}.md"
            if slug and rec_id and path.name != expected_name:
                errors.append(f"{rel}: filename {path.name!r} should be {expected_name!r}")

            recorder = meta.get("recorder")
            if not recorder or str(recorder) not in actors:
                errors.append(f"{rel}: unknown recorder actor {recorder!r}")

            if meta.get("record_type") == "retirement":
                if not meta.get("retires"):
                    errors.append(f"{rel}: retirement record missing 'retires'")
                if not meta.get("because"):
                    errors.append(f"{rel}: retirement record missing 'because'")
            else:
                source = meta.get("source")
                if not source or str(source) not in actors:
                    errors.append(f"{rel}: unknown source actor {source!r}")
                if meta.get("kind") not in EVIDENCE_KINDS:
                    errors.append(f"{rel}: invalid evidence kind {meta.get('kind')!r}")
                if not meta.get("summary"):
                    errors.append(f"{rel}: missing 'summary'")
                eff = meta.get("effective")
                if not eff or not DATE_RE.match(str(eff)):
                    errors.append(f"{rel}: missing or invalid 'effective' date {eff!r}")
                rev = meta.get("review_after")
                if rev and not DATE_RE.match(str(rev)):
                    errors.append(f"{rel}: invalid 'review_after' date {rev!r}")
                if meta.get("supersedes") and not meta.get("because"):
                    errors.append(f"{rel}: 'supersedes' requires 'because'")

            parsed_memories.append({"meta": meta, "body": body, "path": path})

    # Cross-record memory graph + Human > Bot truth hierarchy validation
    by_id: Dict[str, Dict[str, Any]] = {
        str(r["meta"].get("id")): r for r in parsed_memories if r["meta"].get("id")
    }
    for rec in parsed_memories:
        rel = rec["path"].relative_to(root)
        m = rec["meta"]
        key = m.get("key")
        sup = m.get("supersedes")
        if sup:
            target = by_id.get(str(sup))
            if not target:
                errors.append(f"{rel}: supersedes unknown record id {sup!r}")
            else:
                if target["meta"].get("key") != key:
                    errors.append(f"{rel}: supersedes record {sup!r} belonging to different key")
                if _is_authoritative_human_record(target, actors) and not _is_authoritative_human_record(rec, actors):
                    errors.append(
                        f"{rel}: automated/inference record {m.get('id')!r} cannot supersede "
                        f"human-authored record {sup!r} (use alternative_to instead)"
                    )
        alt = m.get("alternative_to")
        if alt:
            target = by_id.get(str(alt))
            if not target:
                errors.append(f"{rel}: alternative_to references unknown record id {alt!r}")
            elif target["meta"].get("key") != key:
                errors.append(f"{rel}: alternative_to {alt!r} belongs to different key")
        if m.get("record_type") == "retirement":
            ret_list = m.get("retires", [])
            if isinstance(ret_list, str):
                ret_list = [ret_list]
            rec_actor = actors.get(str(m.get("recorder")), {})
            for rid in ret_list:
                target = by_id.get(str(rid))
                if not target:
                    errors.append(f"{rel}: retires unknown record id {rid!r}")
                elif _is_authoritative_human_record(target, actors) and rec_actor.get("type") != "human":
                    errors.append(
                        f"{rel}: non-human recorder {m.get('recorder')!r} cannot retire human-authored record {rid!r}"
                    )

    # 3. Validate plans/
    for bucket, allowed_statuses in (("active", ("active",)), ("archive", ("done", "abandoned"))):
        folder = root / "plans" / bucket
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            rel = path.relative_to(root)
            raw = path.read_text(encoding="utf-8")
            for secret_label in scan_for_secrets(raw):
                errors.append(f"{rel}: potential secret detected ({secret_label})")
            try:
                meta, _ = parse_frontmatter(raw)
            except CommonsError as exc:
                errors.append(f"{rel}: {exc}")
                continue
            counts["plans"] += 1
            slug = str(meta.get("slug", ""))
            if slug != path.stem:
                errors.append(f"{rel}: plan slug {slug!r} does not match filename {path.stem!r}")
            author = meta.get("author")
            if not author or str(author) not in actors:
                errors.append(f"{rel}: unknown plan author {author!r}")
            status = meta.get("status")
            if status not in allowed_statuses:
                errors.append(
                    f"{rel}: plan in plans/{bucket}/ has status {status!r} "
                    f"(expected {', '.join(allowed_statuses)})"
                )
            if not meta.get("summary"):
                errors.append(f"{rel}: missing plan 'summary'")

    # 4. Validate prompts/
    prompts_dir = root / "prompts"
    if prompts_dir.is_dir():
        for path in sorted(prompts_dir.glob("*.md")):
            rel = path.relative_to(root)
            raw = path.read_text(encoding="utf-8")
            for secret_label in scan_for_secrets(raw):
                errors.append(f"{rel}: potential secret detected ({secret_label})")
            try:
                meta, body = parse_frontmatter(raw)
            except CommonsError as exc:
                errors.append(f"{rel}: {exc}")
                continue
            counts["prompts"] += 1
            if not meta.get("name"):
                errors.append(f"{rel}: missing prompt 'name'")
            if not meta.get("description"):
                errors.append(f"{rel}: missing prompt 'description'")
            targets = meta.get("targets", [])
            if not isinstance(targets, list) or not targets:
                errors.append(f"{rel}: prompt must declare a non-empty 'targets' list")
            else:
                for t in targets:
                    if t not in PROMPT_TARGETS:
                        errors.append(f"{rel}: invalid prompt target {t!r}")
            perms = meta.get("permissions", "read-only")
            if perms not in PROMPT_PERMISSIONS:
                errors.append(f"{rel}: invalid permissions {perms!r}")
            if isinstance(targets, list) and "github-actions" in targets and perms != "read-only":
                errors.append(
                    f"{rel}: github-actions prompt must use permissions: read-only "
                    "(declare gated mutations in safe_outputs)"
                )
            safe_outputs = meta.get("safe_outputs", ["none"])
            if not isinstance(safe_outputs, list):
                errors.append(f"{rel}: 'safe_outputs' must be a list")
            else:
                for so in safe_outputs:
                    if so not in SAFE_OUTPUTS:
                        errors.append(f"{rel}: invalid safe_output {so!r}")
            if not isinstance(meta.get("staged", True), bool):
                errors.append(f"{rel}: 'staged' must be a boolean (true or false)")
            if not body.strip():
                errors.append(f"{rel}: prompt body cannot be empty")

    return errors, counts


def cmd_check(root: Path, args: argparse.Namespace) -> int:
    errors, counts = validate_store(root)
    if args.json:
        print(json.dumps({"ok": len(errors) == 0, "counts": counts, "errors": errors}, indent=2))
        return 0 if not errors else 1
    if errors:
        print(f"FAILED: {len(errors)} validation error(s):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print(
        f"OK: {counts['actors']} actors, {counts['memories']} memories, "
        f"{counts['plans']} plans, {counts['prompts']} prompts valid."
    )
    return 0


# ---------------------------------------------------------------------------
# CLI wiring
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="commons",
        description="Git-native team memory, active plans, and shared prompts CLI.",
    )
    parser.add_argument("--root", help="Path to the agentic-commons repository root.")
    sub = parser.add_subparsers(dest="command", required=True)

    # register
    p_reg = sub.add_parser("register", help="Register a human, agent, or CI job actor.")
    p_reg.add_argument("actor_id", help="Stable actor slug (e.g., alice, claude-code, pr-miner).")
    p_reg.add_argument("--type", required=True, help=f"Actor type: {', '.join(ACTOR_TYPES)}.")
    p_reg.add_argument("--name", required=True, help="Display name.")
    p_reg.add_argument("--handle", help="Optional GitHub handle.")
    p_reg.add_argument("--model", help="Optional model identifier for agent/job actors.")
    p_reg.add_argument("--update", action="store_true", help="Overwrite an existing actor entry.")
    p_reg.set_defaults(func=cmd_register)

    # actors
    p_actors = sub.add_parser("actors", help="List registered actors.")
    p_actors.add_argument("--json", action="store_true", help="Output JSON.")
    p_actors.set_defaults(func=cmd_actors)

    # add
    p_add = sub.add_parser("add", help="Add an immutable provenance-tracked memory record.")
    p_add.add_argument("key", help=f"Memory key as <category>/<slug> ({', '.join(MEMORY_CATEGORIES)}).")
    p_add.add_argument("--source", required=True, help="Actor ID who originated the fact/decision.")
    p_add.add_argument("--recorder", required=True, help="Actor ID recording this entry.")
    p_add.add_argument("--kind", required=True, help=f"Evidence kind: {', '.join(EVIDENCE_KINDS)}.")
    p_add.add_argument("--repos", default="*", help="Comma-separated repo names or '*' for cross-repo.")
    p_add.add_argument("--summary", required=True, help="Short one-line summary for index views.")
    p_add.add_argument("--text", help="Markdown body (pass '-' to read from stdin).")
    p_add.add_argument("--file", help="Path to Markdown body file.")
    p_add.add_argument("--effective", help="Effective date (YYYY-MM-DD, defaults to today UTC).")
    p_add.add_argument("--review-after", help="Optional freshness review date (YYYY-MM-DD).")
    p_add.add_argument("--ref", help="Evidence reference (PR URL, issue, commit, doc).")
    p_add.add_argument("--aliases", help="Comma-separated search aliases.")
    p_add.add_argument("--supersedes", help="Live record ID this entry replaces.")
    p_add.add_argument("--because", help="Reason for superseding a prior record.")
    p_add.add_argument("--alternative", help="Live record ID this entry conflicts with / offers an alternative to.")
    p_add.set_defaults(func=cmd_add)

    # read
    p_read = sub.add_parser("read", help="Read live record(s) or full history for a memory key.")
    p_read.add_argument("key", help="Memory key (<category>/<slug>).")
    p_read.add_argument("--history", action="store_true", help="Show full revision history.")
    p_read.add_argument("--json", action="store_true", help="Output JSON.")
    p_read.set_defaults(func=cmd_read)

    # list
    p_list = sub.add_parser("list", help="List memory topics.")
    p_list.add_argument("--category", help="Filter by category.")
    p_list.add_argument("--repo", help="Filter to memories matching this repo (plus '*').")
    p_list.add_argument("--include-retired", action="store_true", help="Include retired topics.")
    p_list.add_argument("--json", action="store_true", help="Output JSON.")
    p_list.set_defaults(func=cmd_list)

    # retire
    p_ret = sub.add_parser("retire", help="Retire a memory topic without deleting history.")
    p_ret.add_argument("key", help="Memory key (<category>/<slug>).")
    p_ret.add_argument("--recorder", required=True, help="Actor ID retiring the topic.")
    p_ret.add_argument("--because", required=True, help="Reason for retiring.")
    p_ret.add_argument("--into", help="Optional replacement topic key.")
    p_ret.add_argument("--ref", help="Optional reference link/note.")
    p_ret.set_defaults(func=cmd_retire)

    # plan / plans
    p_plan = sub.add_parser("plan", aliases=["plans"], help="Manage active and archived team plans.")
    plan_sub = p_plan.add_subparsers(dest="plan_command", required=True)

    p_pnew = plan_sub.add_parser("new", help="Create or update an active plan beacon.")
    p_pnew.add_argument("slug", help="Plan slug (e.g., auth-token-rotation).")
    p_pnew.add_argument("--title", required=True, help="Human-readable plan title.")
    p_pnew.add_argument("--author", required=True, help="Registered actor ID.")
    p_pnew.add_argument("--repos", default="*", help="Comma-separated repo names or '*'.")
    p_pnew.add_argument("--branch", help="Optional git branch name.")
    p_pnew.add_argument("--areas", help="Optional comma-separated code areas/paths touched.")
    p_pnew.add_argument("--summary", required=True, help="Short 1-line summary for context briefs.")
    p_pnew.add_argument("--text", help="Plan body (pass '-' for stdin).")
    p_pnew.add_argument("--file", help="Path to plan body file.")
    p_pnew.add_argument("--update", action="store_true", help="Update an existing active plan.")
    p_pnew.set_defaults(func=cmd_plan_new)

    p_plist = plan_sub.add_parser("list", help="List active (and optionally archived) plans.")
    p_plist.add_argument("--repo", help="Filter plans matching this repo (plus '*').")
    p_plist.add_argument("--include-archived", action="store_true", help="Include archived plans.")
    p_plist.add_argument("--json", action="store_true", help="Output JSON.")
    p_plist.set_defaults(func=cmd_plan_list)

    p_pread = plan_sub.add_parser("read", help="Read an active or archived plan.")
    p_pread.add_argument("slug", help="Plan slug.")
    p_pread.add_argument("--json", action="store_true", help="Output JSON.")
    p_pread.set_defaults(func=cmd_plan_read)

    p_pclose = plan_sub.add_parser("close", help="Archive an active plan as done or abandoned.")
    p_pclose.add_argument("slug", help="Active plan slug.")
    p_pclose.add_argument("--status", default="done", help="Closing status: done or abandoned.")
    p_pclose.add_argument("--note", help="Optional closing note (e.g., PR link or distilled memory keys).")
    p_pclose.set_defaults(func=cmd_plan_close)

    # prompt / prompts
    p_prompt = sub.add_parser(
        "prompt", aliases=["prompts"], help="Manage dual-target scheduled and reusable prompts."
    )
    prompt_sub = p_prompt.add_subparsers(dest="prompt_command", required=True)

    p_prnew = prompt_sub.add_parser("new", help="Create or update a versioned prompt.")
    p_prnew.add_argument("slug", help="Prompt slug (e.g., sentry-daily-triage).")
    p_prnew.add_argument("--name", required=True, help="Human-readable prompt name.")
    p_prnew.add_argument("--description", required=True, help="One-line purpose.")
    p_prnew.add_argument("--schedule", default="manual", help="Cron expression, 'manual', or 'event'.")
    p_prnew.add_argument(
        "--targets",
        default="github-actions,claude-enterprise",
        help=f"Comma-separated targets: {', '.join(PROMPT_TARGETS)}.",
    )
    p_prnew.add_argument("--repos", default="*", help="Comma-separated repo names or '*'.")
    p_prnew.add_argument(
        "--permissions",
        default="read-only",
        help=f"Execution permissions: {', '.join(PROMPT_PERMISSIONS)}.",
    )
    p_prnew.add_argument(
        "--safe-outputs",
        default="none",
        help=f"Comma-separated gated outputs: {', '.join(SAFE_OUTPUTS)}.",
    )
    p_prnew.add_argument("--staged", default="true", help="Dry-run staged mode (true|false, default true).")
    p_prnew.add_argument("--tools", help="Optional comma-separated external tools/MCPs (e.g., sentry,logfire).")
    p_prnew.add_argument("--text", help="Prompt instruction body (pass '-' for stdin).")
    p_prnew.add_argument("--file", help="Path to prompt body file.")
    p_prnew.add_argument("--update", action="store_true", help="Overwrite an existing prompt.")
    p_prnew.set_defaults(func=cmd_prompt_new)

    p_prlist = prompt_sub.add_parser("list", help="List versioned prompts.")
    p_prlist.add_argument("--target", help=f"Filter by target: {', '.join(PROMPT_TARGETS)}.")
    p_prlist.add_argument("--repo", help="Filter prompts matching this repo (plus '*').")
    p_prlist.add_argument("--json", action="store_true", help="Output JSON.")
    p_prlist.set_defaults(func=cmd_prompt_list)

    p_prshow = prompt_sub.add_parser("show", help="Display a prompt (or --body-only for runners/Claude Enterprise).")
    p_prshow.add_argument("slug", help="Prompt slug.")
    p_prshow.add_argument("--body-only", action="store_true", help="Emit only Markdown instructions without frontmatter.")
    p_prshow.add_argument("--json", action="store_true", help="Output JSON.")
    p_prshow.set_defaults(func=cmd_prompt_show)

    # context
    p_ctx = sub.add_parser("context", help="Print a token-budgeted, repo-scoped commons brief.")
    p_ctx.add_argument("--repo", help="Target repo name (defaults to auto-detected git repo).")
    p_ctx.add_argument("--cwd", help="Working directory for git repo auto-detection.")
    p_ctx.add_argument("--all", action="store_true", help="Include all repos without scoping.")
    p_ctx.add_argument("--as-of", help="Reference date (YYYY-MM-DD) for staleness flags.")
    p_ctx.set_defaults(func=cmd_context)

    # search
    p_search = sub.add_parser("search", help="Keyword search across live memories and active plans.")
    p_search.add_argument("words", nargs="+", help="Search keywords.")
    p_search.add_argument("--repo", help="Optional repo scope filter.")
    p_search.add_argument("--category", help="Optional category filter (or 'plans').")
    p_search.add_argument("--limit", type=int, default=10, help="Max results (default 10).")
    p_search.add_argument("--json", action="store_true", help="Output JSON.")
    p_search.set_defaults(func=cmd_search)

    # recall
    p_recall = sub.add_parser(
        "recall", help="Noise-gated prompt-hook recall (emits only clear repo-scoped matches)."
    )
    p_recall.add_argument("text", nargs="+", help="User prompt text to match against.")
    p_recall.add_argument("--repo", help="Target repo name (defaults to auto-detected git repo).")
    p_recall.add_argument("--cwd", help="Working directory for git repo auto-detection.")
    p_recall.add_argument("--all", action="store_true", help="Search across all repos.")
    p_recall.add_argument("--limit", type=int, default=4, help="Max matches to return (default 4).")
    p_recall.set_defaults(func=cmd_recall)

    # review
    p_rev = sub.add_parser("review", help="List conflicts, stale memories/plans, and bot proposals.")
    p_rev.add_argument("--as-of", help="Reference date (YYYY-MM-DD, defaults to today UTC).")
    p_rev.add_argument("--stale-plan-days", type=int, default=14, help="Days before an active plan is stale.")
    p_rev.add_argument("--json", action="store_true", help="Output JSON.")
    p_rev.set_defaults(func=cmd_review)

    # check
    p_chk = sub.add_parser(
        "check", help="Validate all actors, memories, plans, prompts, truth rules, and secret hygiene."
    )
    p_chk.add_argument("--json", action="store_true", help="Output JSON.")
    p_chk.set_defaults(func=cmd_check)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    root = Path(args.root).expanduser().resolve() if args.root else default_root()
    try:
        return args.func(root, args)
    except CommonsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
