"""Versioned schema migrations with forward (up) and backward (down) steps.

Each version is NNNN_name with NNNN_name.up.sql and NNNN_name.down.sql in database/migrations.
Applied versions are recorded in schema_migrations. A pg_advisory_lock serialises concurrent runs.

Usage (DATABASE_URL or PLATFORM_DATABASE_URL must be set):
  python scripts/migrate.py up               apply every pending version
  python scripts/migrate.py down [--steps N] roll back the last N applied versions (default 1)
  python scripts/migrate.py down --all       roll back everything
  python scripts/migrate.py status           list versions and whether each is applied
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT / "database" / "migrations"
LOCK_KEY = 726_026_001
_NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.(up|down)\.sql$")


@dataclass(frozen=True)
class Migration:
    version: str
    up: Path
    down: Path


def discover(directory: Path = DEFAULT_DIR) -> list[Migration]:
    """Pair every .up.sql with its .down.sql. A missing half is an error, so no version is one-way."""
    ups: dict[str, Path] = {}
    downs: dict[str, Path] = {}
    for path in directory.iterdir():
        match = _NAME.match(path.name)
        if not match:
            continue
        version = f"{match.group(1)}_{match.group(2)}"
        (ups if match.group(3) == "up" else downs)[version] = path
    unpaired = sorted(set(ups) ^ set(downs))
    if unpaired:
        raise ValueError(f"migrations without a matching up/down pair: {unpaired}")
    return [Migration(v, ups[v], downs[v]) for v in sorted(ups)]


def pending(migrations: list[Migration], applied: set[str]) -> list[Migration]:
    return [m for m in migrations if m.version not in applied]


def rollback_plan(migrations: list[Migration], applied: set[str], steps: int | None) -> list[Migration]:
    """The applied versions to revert, newest first. steps=None means all of them."""
    if steps is not None and steps < 1:
        raise ValueError("steps must be at least 1")
    done = [m for m in reversed(migrations) if m.version in applied]
    return done if steps is None else done[:steps]


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL") or os.environ.get("PLATFORM_DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL or PLATFORM_DATABASE_URL is required")
    return url


def _ensure_table(cur) -> None:  # type: ignore[no-untyped-def]
    cur.execute("CREATE TABLE IF NOT EXISTS schema_migrations ("
                " version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")


def _applied(cur) -> set[str]:  # type: ignore[no-untyped-def]
    cur.execute("SELECT version FROM schema_migrations")
    return {row[0] for row in cur.fetchall()}


def _run(url: str, action) -> list[str]:  # type: ignore[no-untyped-def]
    import psycopg

    with psycopg.connect(url, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
            try:
                _ensure_table(cur)
                conn.commit()
                return action(conn, cur)
            except Exception:
                conn.rollback()
                raise
            finally:
                cur.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
                conn.commit()


def upgrade(url: str, directory: Path = DEFAULT_DIR) -> list[str]:
    migrations = discover(directory)

    def action(conn, cur) -> list[str]:  # type: ignore[no-untyped-def]
        done: list[str] = []
        for m in pending(migrations, _applied(cur)):
            cur.execute(m.up.read_text(encoding="utf-8"))
            cur.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (m.version,))
            conn.commit()
            done.append(m.version)
        return done

    return _run(url, action)


def downgrade(url: str, steps: int | None = 1, directory: Path = DEFAULT_DIR) -> list[str]:
    migrations = discover(directory)

    def action(conn, cur) -> list[str]:  # type: ignore[no-untyped-def]
        done: list[str] = []
        for m in rollback_plan(migrations, _applied(cur), steps):
            cur.execute(m.down.read_text(encoding="utf-8"))
            cur.execute("DELETE FROM schema_migrations WHERE version = %s", (m.version,))
            conn.commit()
            done.append(m.version)
        return done

    return _run(url, action)


def status(url: str, directory: Path = DEFAULT_DIR) -> list[tuple[str, bool]]:
    migrations = discover(directory)

    def action(conn, cur) -> list[tuple[str, bool]]:  # type: ignore[no-untyped-def]
        applied = _applied(cur)
        return [(m.version, m.version in applied) for m in migrations]

    return _run(url, action)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Apply or roll back platform schema migrations.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("up", help="apply pending migrations")
    down = sub.add_parser("down", help="roll back migrations")
    group = down.add_mutually_exclusive_group()
    group.add_argument("--steps", type=int, default=1)
    group.add_argument("--all", action="store_true")
    sub.add_parser("status", help="show applied versions")
    args = parser.parse_args(argv)

    url = _database_url()
    if args.command == "up":
        done = upgrade(url)
        print(f"applied {len(done)} migration(s): {', '.join(done) or 'none'}")
    elif args.command == "down":
        done = downgrade(url, None if args.all else args.steps)
        print(f"rolled back {len(done)} migration(s): {', '.join(done) or 'none'}")
    else:
        for version, applied in status(url):
            print(f"{version}\t{'applied' if applied else 'pending'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
