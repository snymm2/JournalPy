import tempfile
import unittest
from pathlib import Path

from database.db import get_connection, initialize_database
from services.journal_service import create_journal_entry, post_journal_entry
from services.period_service import close_period, reopen_period
from services.reversal_service import create_reversal_draft
from services.backup_service import backup_database, restore_database


class Milestone1Tests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.db"
        initialize_database(self.db_path)
        conn = get_connection(self.db_path)
        with conn:
            conn.execute("""
                INSERT INTO fiscal_years (year_name, start_date, end_date)
                VALUES ('FY-2026', '2026-01-01', '2026-12-31')
            """)
            fiscal_year_id = conn.execute(
                "SELECT fiscal_year_id FROM fiscal_years"
            ).fetchone()["fiscal_year_id"]
            conn.execute("""
                INSERT INTO accounting_periods
                (fiscal_year_id, period_name, start_date, end_date)
                VALUES (?, 'Period 1', '2026-01-01', '2026-12-31')
            """, (fiscal_year_id,))
            conn.execute("""
                INSERT INTO journal_entry_types (type_name, voucher_prefix)
                VALUES ('Journal Voucher', 'JV')
            """)
            conn.execute("""
                INSERT INTO accounts (account_code, account_name, account_type)
                VALUES ('1001', 'Cash', 'ASSET'), ('5001', 'Expense', 'EXPENSE')
            """)
        conn.close()

        conn = get_connection(self.db_path)
        self.period_id = conn.execute(
            "SELECT period_id FROM accounting_periods"
        ).fetchone()["period_id"]
        self.entry_type_id = conn.execute(
            "SELECT entry_type_id FROM journal_entry_types"
        ).fetchone()["entry_type_id"]
        self.cash_id = conn.execute(
            "SELECT account_id FROM accounts WHERE account_code='1001'"
        ).fetchone()["account_id"]
        self.expense_id = conn.execute(
            "SELECT account_id FROM accounts WHERE account_code='5001'"
        ).fetchone()["account_id"]
        conn.close()

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_posted_entry(self):
        entry_id = create_journal_entry(
            None, "2026-06-01", self.period_id, self.entry_type_id,
            "Original", [
                {"account_id": self.expense_id, "debit_paisa": 1000, "credit_paisa": 0},
                {"account_id": self.cash_id, "debit_paisa": 0, "credit_paisa": 1000},
            ], db_path=self.db_path,
        )
        post_journal_entry(entry_id, self.db_path)
        return entry_id

    def test_close_reopen_period_and_closed_period_rejects_entries(self):
        close_period(self.period_id, self.db_path)
        with self.assertRaises(ValueError):
            create_journal_entry(
                None, "2026-06-01", self.period_id, self.entry_type_id,
                "Closed", [
                    {"account_id": self.expense_id, "debit_paisa": 1000, "credit_paisa": 0},
                    {"account_id": self.cash_id, "debit_paisa": 0, "credit_paisa": 1000},
                ], db_path=self.db_path,
            )
        reopen_period(self.period_id, self.db_path)
        create_journal_entry(
            None, "2026-06-01", self.period_id, self.entry_type_id,
            "Open", [
                {"account_id": self.expense_id, "debit_paisa": 1000, "credit_paisa": 0},
                {"account_id": self.cash_id, "debit_paisa": 0, "credit_paisa": 1000},
            ], db_path=self.db_path,
        )

    def test_reversal_creates_balanced_linked_draft_and_cannot_repeat(self):
        entry_id = self.create_posted_entry()
        reversal_id = create_reversal_draft(entry_id, self.db_path)
        conn = get_connection(self.db_path)
        reversal = conn.execute(
            "SELECT status, reversal_of_entry_id FROM journal_entries WHERE entry_id=?",
            (reversal_id,),
        ).fetchone()
        lines = conn.execute(
            "SELECT debit_paisa, credit_paisa FROM journal_entry_lines WHERE entry_id=?",
            (reversal_id,),
        ).fetchall()
        conn.close()
        self.assertEqual(reversal["status"], "DRAFT")
        self.assertEqual(reversal["reversal_of_entry_id"], entry_id)
        self.assertEqual(
            sum(row["debit_paisa"] for row in lines),
            sum(row["credit_paisa"] for row in lines),
        )
        with self.assertRaises(ValueError):
            create_reversal_draft(entry_id, self.db_path)

    def test_backup_restore_round_trip_and_safety_backup(self):
        backup = Path(self.temp_dir.name) / "backup.db"
        backup_database(backup, self.db_path)
        self.assertTrue(backup.exists())
        conn = get_connection(self.db_path)
        with conn:
            conn.execute("""
                UPDATE accounts SET account_name='Changed' WHERE account_code='1001'
            """)
        conn.close()
        safety = restore_database(backup, self.db_path)
        self.assertTrue(Path(safety).exists())
        conn = get_connection(self.db_path)
        name = conn.execute(
            "SELECT account_name FROM accounts WHERE account_code='1001'"
        ).fetchone()["account_name"]
        conn.close()
        self.assertEqual(name, "Cash")


if __name__ == "__main__":
    unittest.main()
