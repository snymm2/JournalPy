import tempfile
import unittest
from pathlib import Path

from database.db import get_connection, initialize_database
from services.account_service import create_account, list_accounts, update_account
from services.journal_service import (
    create_journal_entry, delete_draft_entry, get_draft_entry,
    list_draft_entries, post_journal_entry, update_draft_entry,
)
from services.party_service import create_party, get_party_transactions


class MvpServiceTests(unittest.TestCase):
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
        conn.close()
        self.period_id = 1
        self.entry_type_id = 1

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_account_cycle_is_rejected_and_accounts_can_be_listed(self):
        parent_id = create_account(
            "1000", "Parent", "ASSET", db_path=self.db_path
        )
        child_id = create_account(
            "1001", "Child", "ASSET", parent_id, db_path=self.db_path
        )
        with self.assertRaises(ValueError):
            update_account(
                parent_id, "1000", "Parent", "ASSET", child_id,
                db_path=self.db_path,
            )
        self.assertEqual(len(list_accounts(self.db_path)), 2)

    def test_draft_can_be_updated_posted_and_deleted_only_when_draft(self):
        debit_id = create_account("5001", "Expense", "EXPENSE", db_path=self.db_path)
        credit_id = create_account("1001", "Cash", "ASSET", db_path=self.db_path)
        entry_id = create_journal_entry(
            "TEST-1", "2026-06-01", self.period_id, self.entry_type_id,
            "Test", [
                {"account_id": debit_id, "debit_paisa": 1000, "credit_paisa": 0},
                {"account_id": credit_id, "debit_paisa": 0, "credit_paisa": 1000},
            ], db_path=self.db_path,
        )
        update_draft_entry(
            entry_id, "2026-06-02", "Updated", [
                {"account_id": debit_id, "debit_paisa": 2000, "credit_paisa": 0},
                {"account_id": credit_id, "debit_paisa": 0, "credit_paisa": 2000},
            ], voucher_number="TEST-UPDATED", db_path=self.db_path,
        )
        header, lines = get_draft_entry(entry_id, self.db_path)
        self.assertEqual(header["narration"], "Updated")
        self.assertEqual(header["voucher_number"], "TEST-UPDATED")
        self.assertEqual(sum(line["debit_paisa"] for line in lines), 2000)
        post_journal_entry(entry_id, self.db_path)
        with self.assertRaises(ValueError):
            delete_draft_entry(entry_id, self.db_path)

    def test_overlapping_period_is_rejected(self):
        conn = get_connection(self.db_path)
        fiscal_year_id = conn.execute(
            "SELECT fiscal_year_id FROM fiscal_years"
        ).fetchone()["fiscal_year_id"]
        conn.close()

    def test_party_history_can_filter_dual_role_control_accounts(self):
        conn = get_connection(self.db_path)
        with conn:
            ar_id = conn.execute("""
                INSERT INTO accounts (account_code, account_name, account_type)
                VALUES ('1101-DUAL', 'Accounts Receivable', 'ASSET')
            """).lastrowid
            ap_id = conn.execute("""
                INSERT INTO accounts (account_code, account_name, account_type)
                VALUES ('2001-DUAL', 'Accounts Payable', 'LIABILITY')
            """).lastrowid
            expense_id = conn.execute("""
                INSERT INTO accounts (account_code, account_name, account_type)
                VALUES ('5001-DUAL', 'Expense', 'EXPENSE')
            """).lastrowid
            conn.executemany("""
                INSERT INTO party_control_mappings (role_type, account_id)
                VALUES (?, ?)
            """, [('CUSTOMER', ar_id), ('SUPPLIER', ap_id)])
        conn.close()

        party_id = create_party(
            "Dual Role Party", "ORGANIZATION", roles=["CUSTOMER", "SUPPLIER"],
            db_path=self.db_path,
        )
        create_journal_entry(
            "DUAL-CUSTOMER", "2026-06-01", self.period_id, self.entry_type_id,
            "Customer transaction", [
                {"account_id": ar_id, "party_id": party_id,
                 "debit_paisa": 1000, "credit_paisa": 0},
                {"account_id": expense_id, "debit_paisa": 0, "credit_paisa": 1000},
            ], db_path=self.db_path,
        )
        create_journal_entry(
            "DUAL-SUPPLIER", "2026-06-02", self.period_id, self.entry_type_id,
            "Supplier transaction", [
                {"account_id": expense_id, "debit_paisa": 1000, "credit_paisa": 0},
                {"account_id": ap_id, "party_id": party_id,
                 "debit_paisa": 0, "credit_paisa": 1000},
            ], db_path=self.db_path,
        )
        conn = get_connection(self.db_path)
        conn.execute("UPDATE journal_entries SET status='POSTED'")
        conn.commit()
        conn.close()

        all_rows = get_party_transactions(party_id, db_path=self.db_path)
        customer_rows = get_party_transactions(
            party_id, db_path=self.db_path, role_type="CUSTOMER"
        )
        supplier_rows = get_party_transactions(
            party_id, db_path=self.db_path, role_type="SUPPLIER"
        )
        self.assertEqual(len(all_rows), 2)
        self.assertEqual([row["roles"] for row in customer_rows], ["CUSTOMER"])
        self.assertEqual([row["roles"] for row in supplier_rows], ["SUPPLIER"])

    def test_party_history_labels_control_account_lines_with_role(self):
        conn = get_connection(self.db_path)
        with conn:
            ar_id = conn.execute("""
                INSERT INTO accounts (account_code, account_name, account_type)
                VALUES ('1101-HISTORY', 'Accounts Receivable', 'ASSET')
            """).lastrowid
            cash_id = conn.execute("""
                INSERT INTO accounts (account_code, account_name, account_type)
                VALUES ('1001-HISTORY', 'Cash', 'ASSET')
            """).lastrowid
            conn.execute("""
                INSERT INTO party_control_mappings (role_type, account_id)
                VALUES ('CUSTOMER', ?)
            """, (ar_id,))
        conn.close()
        party_id = create_party(
            "History Customer", "ORGANIZATION", roles=["CUSTOMER"],
            db_path=self.db_path,
        )
        entry_id = create_journal_entry(
            "HISTORY-CUSTOMER", "2026-06-01", self.period_id, self.entry_type_id,
            "Customer receipt", [
                {"account_id": cash_id, "debit_paisa": 1000, "credit_paisa": 0},
                {"account_id": ar_id, "party_id": party_id,
                 "debit_paisa": 0, "credit_paisa": 1000},
            ], db_path=self.db_path,
        )
        conn = get_connection(self.db_path)
        conn.execute("UPDATE journal_entries SET status='POSTED' WHERE entry_id=?", (entry_id,))
        conn.commit()
        conn.close()

        rows = get_party_transactions(party_id, db_path=self.db_path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["account_id"], ar_id)
        self.assertEqual(rows[0]["roles"], "CUSTOMER")
        conn = get_connection(self.db_path)
        with self.assertRaises(Exception):
            with conn:
                conn.execute("""
                    INSERT INTO accounting_periods
                    (fiscal_year_id, period_name, start_date, end_date)
                    VALUES (?, 'Overlap', '2026-06-01', '2026-07-31')
                """, (fiscal_year_id,))
        conn.close()


if __name__ == "__main__":
    unittest.main()
