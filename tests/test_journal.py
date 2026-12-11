import tempfile
import unittest
from pathlib import Path

from database.db import initialize_database, get_connection
from services.journal_service import create_journal_entry, post_journal_entry


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.db"
        initialize_database(self.db_path)

        conn = get_connection(self.db_path)
        with conn:
            conn.execute("""
                INSERT INTO fiscal_years (year_name, start_date, end_date)
                VALUES ('Test FY', '2026-01-01', '2026-12-31')
            """)
            fy_id = conn.execute(
                "SELECT fiscal_year_id FROM fiscal_years"
            ).fetchone()["fiscal_year_id"]

            conn.execute("""
                INSERT INTO accounting_periods
                (fiscal_year_id, period_name, start_date, end_date)
                VALUES (?, 'Test Period', '2026-01-01', '2026-12-31')
            """, (fy_id,))

            conn.execute("""
                INSERT INTO journal_entry_types (type_name, voucher_prefix)
                VALUES ('Journal Voucher', 'JV')
            """)

            conn.execute("""
                INSERT INTO accounts
                (account_code, account_name, account_type)
                VALUES ('1001', 'Cash', 'ASSET')
            """)
            conn.execute("""
                INSERT INTO accounts
                (account_code, account_name, account_type)
                VALUES ('5001', 'Expense', 'EXPENSE')
            """)

        self.period_id = 1
        self.entry_type_id = 1
        self.cash_id = 1
        self.expense_id = 2
        conn.close()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_balanced_entry_can_be_posted(self):
        # The service uses the default DB path. For this starter test,
        # exercise the database trigger directly against the temporary DB.
        conn = get_connection(self.db_path)
        with conn:
            conn.execute("""
                INSERT INTO journal_entries
                (voucher_number, entry_date, period_id, entry_type_id, narration)
                VALUES ('TEST-001', '2026-06-01', 1, 1, 'Test transaction')
            """)
            entry_id = conn.execute(
                "SELECT entry_id FROM journal_entries WHERE voucher_number='TEST-001'"
            ).fetchone()["entry_id"]

            conn.execute("""
                INSERT INTO journal_entry_lines
                (entry_id, account_id, debit_paisa, credit_paisa)
                VALUES (?, 2, 10000, 0), (?, 1, 0, 10000)
            """, (entry_id, entry_id))

            conn.execute(
                "UPDATE journal_entries SET status='POSTED' WHERE entry_id=?",
                (entry_id,),
            )

        status = conn.execute(
            "SELECT status FROM journal_entries WHERE entry_id=?",
            (entry_id,),
        ).fetchone()["status"]
        self.assertEqual(status, "POSTED")
        conn.close()

    def test_unbalanced_entry_cannot_be_posted(self):
        conn = get_connection(self.db_path)
        with conn:
            conn.execute("""
                INSERT INTO journal_entries
                (voucher_number, entry_date, period_id, entry_type_id, narration)
                VALUES ('TEST-002', '2026-06-01', 1, 1, 'Unbalanced test')
            """)
            entry_id = conn.execute(
                "SELECT entry_id FROM journal_entries WHERE voucher_number='TEST-002'"
            ).fetchone()["entry_id"]

            conn.execute("""
                INSERT INTO journal_entry_lines
                (entry_id, account_id, debit_paisa, credit_paisa)
                VALUES (?, 2, 10000, 0), (?, 1, 0, 9000)
            """, (entry_id, entry_id))

        with self.assertRaises(Exception):
            conn.execute(
                "UPDATE journal_entries SET status='POSTED' WHERE entry_id=?",
                (entry_id,),
            )
        conn.close()


if __name__ == "__main__":
    unittest.main()
