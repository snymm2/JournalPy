import tempfile
import unittest
from pathlib import Path

from database.db import get_connection, initialize_database
from services.journal_service import create_journal_entry, next_voucher_number


class VoucherNumberingTests(unittest.TestCase):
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
            fiscal_year_id = conn.execute(
                "SELECT fiscal_year_id FROM fiscal_years"
            ).fetchone()["fiscal_year_id"]
            conn.execute("""
                INSERT INTO accounting_periods
                (fiscal_year_id, period_name, start_date, end_date)
                VALUES (?, 'Period', '2026-01-01', '2026-12-31')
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

    def tearDown(self):
        self.temp_dir.cleanup()

    def ids(self):
        conn = get_connection(self.db_path)
        period_id = conn.execute(
            "SELECT period_id FROM accounting_periods"
        ).fetchone()["period_id"]
        type_id = conn.execute(
            "SELECT entry_type_id FROM journal_entry_types"
        ).fetchone()["entry_type_id"]
        cash_id = conn.execute(
            "SELECT account_id FROM accounts WHERE account_code='1001'"
        ).fetchone()["account_id"]
        expense_id = conn.execute(
            "SELECT account_id FROM accounts WHERE account_code='5001'"
        ).fetchone()["account_id"]
        conn.close()
        return period_id, type_id, cash_id, expense_id

    def test_suggested_voucher_number_is_year_and_type_scoped(self):
        period_id, type_id, cash_id, expense_id = self.ids()
        voucher = next_voucher_number(type_id, "2026-06-01", self.db_path)
        self.assertEqual(voucher, "JV-2026-000001")

        create_journal_entry(
            None, "2026-06-01", period_id, type_id, "Test", [
                {"account_id": expense_id, "debit_paisa": 100, "credit_paisa": 0},
                {"account_id": cash_id, "debit_paisa": 0, "credit_paisa": 100},
            ], db_path=self.db_path,
        )
        self.assertEqual(
            next_voucher_number(type_id, "2026-06-02", self.db_path),
            "JV-2026-000002",
        )
        self.assertEqual(
            next_voucher_number(type_id, "2027-06-02", self.db_path),
            "JV-2027-000001",
        )

    def test_manual_voucher_is_preserved(self):
        period_id, type_id, cash_id, expense_id = self.ids()
        entry_id = create_journal_entry(
            "CUSTOM-1", "2026-06-01", period_id, type_id, "Manual", [
                {"account_id": expense_id, "debit_paisa": 100, "credit_paisa": 0},
                {"account_id": cash_id, "debit_paisa": 0, "credit_paisa": 100},
            ], db_path=self.db_path,
        )
        conn = get_connection(self.db_path)
        voucher = conn.execute(
            "SELECT voucher_number FROM journal_entries WHERE entry_id=?",
            (entry_id,),
        ).fetchone()["voucher_number"]
        conn.close()
        self.assertEqual(voucher, "CUSTOM-1")


if __name__ == "__main__":
    unittest.main()
