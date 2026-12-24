import re
from pathlib import Path

from database.db import get_connection


MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def applied_versions(db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        exists = conn.execute("""
            SELECT 1 FROM sqlite_master
            WHERE type='table' AND name='schema_migrations'
        """).fetchone()
        if not exists:
            return set()
        return {
            row["version"]
            for row in conn.execute(
                "SELECT version FROM schema_migrations"
            ).fetchall()
        }
    finally:
        conn.close()


def run_migrations(db_path=None):
    migrations = []
    if MIGRATIONS_DIR.exists():
        for path in MIGRATIONS_DIR.glob("*.sql"):
            match = re.match(r"^(\d+)_", path.name)
            if match:
                migrations.append((int(match.group(1)), path))
    migrations.sort()

    conn = get_connection(db_path) if db_path else get_connection()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                description TEXT
            )
        """)
        conn.commit()
        applied = {
            row["version"] for row in conn.execute(
                "SELECT version FROM schema_migrations"
            ).fetchall()
        }
        for version, path in migrations:
            if version == 1 or version in applied:
                continue
            sql = path.read_text(encoding="utf-8")
            with conn:
                conn.executescript(sql)
                conn.execute(
                    "INSERT INTO schema_migrations (version, description) VALUES (?, ?)",
                    (version, path.stem),
                )
        latest = max((version for version, _ in migrations), default=1)
        db_latest = max(applied | {
            row["version"] for row in conn.execute(
                "SELECT version FROM schema_migrations"
            ).fetchall()
        }, default=1)
        if db_latest > latest:
            raise RuntimeError(
                f"Database schema version {db_latest} is newer than supported version {latest}"
            )
        return latest
    finally:
        conn.close()
