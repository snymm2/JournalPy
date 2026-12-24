import tempfile
import unittest
from pathlib import Path

from database.db import get_connection, initialize_database
from reports.ledger import get_account_ledger
from reports.trial_balance import get_trial_balance


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.db"
        initialize_database(self.db_path)
        conn = get_connection(self.db_path)
        with conn:
            conn.execute("""
                INSERT INTO fiscal_years (year_name, start_date, end_date)
                VALUES ('FY', '2026-01-01', '2026-12-31')
            """)
            fy = conn.execute(
                "SELECT fiscal_year_id FROM fiscal_years"
            ).fetchone()["fiscal_year_id"]
            conn.execute("""
                INSERT INTO accounting_periods
                (fiscal_year_id, period_name, start_date, end_date)
                VALUES (?, 'Period', '2026-01-01', '2026-12-31')
            """, (fy,))
            conn.execute("""
                INSERT INTO journal_entry_types (type_name, voucher_prefix)
                VALUES ('Journal Voucher', 'JV')
            """)
            conn.execute("""
                INSERT INTO accounts (account_code, account_name, account_type)
                VALUES ('1001', 'Cash', 'ASSET'), ('5001', 'Expense', 'EXPENSE')
            """)
            period = conn.execute(
                "SELECT period_id FROM accounting_periods"
            ).fetchone()["period_id"]
            type_id = conn.execute(
                "SELECT entry_type_id FROM journal_entry_types"
            ).fetchone()["entry_type_id"]
            cash = conn.execute(
                "SELECT account_id FROM accounts WHERE account_code='1001'"
            ).fetchone()["account_id"]
            expense = conn.execute(
                "SELECT account_id FROM accounts WHERE account_code='5001'"
            ).fetchone()["account_id"]
            conn.execute("""
                INSERT INTO journal_entries
                (voucher_number, entry_date, period_id, entry_type_id, narration)
                VALUES ('JV-2026-000001', '2026-06-01', ?, ?, 'Report test')
            """, (period, type_id))
            entry = conn.execute(
                "SELECT entry_id FROM journal_entries"
            ).fetchone()["entry_id"]
            conn.execute("""
                INSERT INTO journal_entry_lines
                (entry_id, account_id, debit_paisa, credit_paisa)
                VALUES (?, ?, 1000, 0), (?, ?, 0, 1000)
            """, (entry, expense, entry, cash))
            conn.execute(
                "UPDATE journal_entries SET status='POSTED' WHERE entry_id=?",
                (entry,),
            )
        conn.close()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_trial_balance_and_ledger_match_posted_entry(self):
        trial = get_trial_balance("2026-06-30", db_path=self.db_path)
        by_code = {row["account_code"]: row for row in trial}
        self.assertEqual(by_code["5001"]["total_debit"], 1000)
        self.assertEqual(by_code["1001"]["total_credit"], 1000)

        conn = get_connection(self.db_path)
        expense = conn.execute(
            "SELECT account_id FROM accounts WHERE account_code='5001'"
        ).fetchone()["account_id"]
        conn.close()
        ledger = get_account_ledger(expense, db_path=self.db_path)
        self.assertEqual(len(ledger), 1)
        self.assertEqual(ledger[0]["running_paisa"], 1000)
        self.assertEqual(ledger[0]["ledger_account_code"], "5001")
        self.assertEqual(ledger[0]["ledger_account_name"], "Expense")
        self.assertEqual(ledger[0]["counterpart_account_name"], "Cash")


if __name__ == "__main__":
    unittest.main()
