import tempfile
import unittest
from pathlib import Path

from database.db import initialize_database, get_connection


class DatabaseStartupTests(unittest.TestCase):
    def test_fresh_database_initializes(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "fresh.db"
            initialize_database(db_path)
            conn = get_connection(db_path)
            try:
                tables = {
                    row["name"] for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                self.assertIn("journal_entries", tables)
                self.assertIn("journal_entry_lines", tables)
                self.assertIn("accounts", tables)
                self.assertIn("parties", tables)
                self.assertEqual(
                    conn.execute("PRAGMA foreign_keys").fetchone()[0], 1
                )
            finally:
                conn.close()

    def test_existing_database_initialization_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "existing.db"
            initialize_database(db_path)
            initialize_database(db_path)
            conn = get_connection(db_path)
            try:
                count = conn.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='table'"
                ).fetchone()[0]
                self.assertGreater(count, 10)
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main()
