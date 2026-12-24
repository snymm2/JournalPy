import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "accounting.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_connection(db_path=DB_PATH):
    """Return a configured SQLite connection."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def initialize_database(db_path=DB_PATH):
    """Create all tables, indexes, and triggers if they do not exist."""
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = get_connection(db_path)
    try:
        conn.executescript(schema)
        conn.execute("""
            INSERT OR IGNORE INTO schema_migrations
            (version, description) VALUES (1, 'Initial JournalPy schema')
        """)
        conn.commit()
    finally:
        conn.close()
    from database.migrations import run_migrations
    run_migrations(db_path)


def clear_database(db_path=DB_PATH):
    """Deletes the local database file and creates a new one from scratch"""
    Path(db_path).unlink(missing_ok=True)
    initialize_database(db_path)
    