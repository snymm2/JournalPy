import tempfile
import unittest
from pathlib import Path

from database.db import get_connection, initialize_database
from database.migrations import applied_versions, run_migrations


class MigrationTests(unittest.TestCase):
    def test_fresh_database_has_baseline_migration_marker(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "test.db"
            initialize_database(db_path)
            self.assertIn(1, applied_versions(db_path))
            self.assertEqual(run_migrations(db_path), 1)
            conn = get_connection(db_path)
            tables = {
                row["name"] for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            conn.close()
            self.assertIn("journal_entries", tables)
            self.assertIn("schema_migrations", tables)


if __name__ == "__main__":
    unittest.main()
