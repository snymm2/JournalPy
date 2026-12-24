import csv
import json
import tempfile
import unittest
from pathlib import Path

from database.db import get_connection, initialize_database
from reports.aging import get_document_aging
from reports.exports import export_csv, export_json
from reports.financial_statements import (
    get_balance_sheet,
    get_profit_and_loss,
)
from reports.trial_balance import get_trial_balance


class Milestone2ReportTests(unittest.TestCase):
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
                VALUES (?, 'Period', '2026-01-01', '2026-12-31')
            """, (fiscal_year_id,))
            conn.execute("""
                INSERT INTO journal_entry_types (type_name, voucher_prefix)
                VALUES ('Journal Voucher', 'JV')
            """)
            conn.executemany("""
                INSERT INTO accounts (account_code, account_name, account_type)
                VALUES (?, ?, ?)
            """, [
                ('1001', 'Cash', 'ASSET'),
                ('2001', 'Payable', 'LIABILITY'),
                ('3001', 'Capital', 'EQUITY'),
                ('4001', 'Sales', 'INCOME'),
                ('5001', 'Expense', 'EXPENSE'),
            ])
            period_id = conn.execute(
                "SELECT period_id FROM accounting_periods"
            ).fetchone()["period_id"]
            type_id = conn.execute(
                "SELECT entry_type_id FROM journal_entry_types"
            ).fetchone()["entry_type_id"]
            ids = {
                row["account_code"]: row["account_id"]
                for row in conn.execute("SELECT account_code, account_id FROM accounts")
            }
            conn.execute("""
                INSERT INTO journal_entries
                (voucher_number, entry_date, period_id, entry_type_id, narration)
                VALUES ('JV-2026-000001', '2026-06-01', ?, ?, 'Test')
            """, (period_id, type_id))
            entry_id = conn.execute(
                "SELECT entry_id FROM journal_entries"
            ).fetchone()["entry_id"]
            conn.executemany("""
                INSERT INTO journal_entry_lines
                (entry_id, account_id, debit_paisa, credit_paisa)
                VALUES (?, ?, ?, ?)
            """, [
                (entry_id, ids["5001"], 1000, 0),
                (entry_id, ids["1001"], 0, 1000),
            ])
            conn.execute(
                "UPDATE journal_entries SET status='POSTED' WHERE entry_id=?",
                (entry_id,),
            )
            conn.execute("""
                INSERT INTO accounting_documents
                (document_type, document_number, document_date, due_date, original_paisa)
                VALUES ('INVOICE', 'INV-1', '2026-06-01', '2026-06-01', 5000)
            """)
        conn.close()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_trial_balance_profit_loss_and_balance_sheet_reconcile(self):
        trial = get_trial_balance("2026-06-30", self.db_path)
        by_code = {row["account_code"]: row for row in trial}
        self.assertEqual(by_code["5001"]["total_debit"], 1000)
        self.assertEqual(by_code["1001"]["total_credit"], 1000)
        pnl = get_profit_and_loss("2026-01-01", "2026-12-31", self.db_path)
        expense = next(row for row in pnl if row["account_code"] == "5001")
        self.assertEqual(expense["income_statement_paisa"], -1000)
        balance_sheet = get_balance_sheet("2026-06-30", self.db_path)
        cash = next(row for row in balance_sheet if row["account_code"] == "1001")
        self.assertEqual(cash["net_paisa"], -1000)

    def test_aging_bucket_boundaries(self):
        conn = get_connection(self.db_path)
        with conn:
            conn.executemany("""
                INSERT INTO accounting_documents
                (document_type, document_number, document_date, due_date, original_paisa)
                VALUES ('INVOICE', ?, '2026-01-01', ?, ?)
            """, [
                ("INV-CURRENT", "2026-06-30", 100),
                ("INV-30", "2026-05-31", 100),
                ("INV-60", "2026-05-01", 100),
                ("INV-90", "2026-04-01", 100),
                ("INV-OVER", "2026-03-31", 100),
            ])
        conn.close()
        rows = get_document_aging("2026-06-30", self.db_path)
        buckets = {row["document_number"]: row["bucket"] for row in rows}
        self.assertEqual(buckets["INV-CURRENT"], "CURRENT")
        self.assertEqual(buckets["INV-30"], "1-30")
        self.assertEqual(buckets["INV-60"], "31-60")
        self.assertEqual(buckets["INV-90"], "61-90")
        self.assertEqual(buckets["INV-OVER"], "90+")

    def test_csv_json_exports_match_report_rows(self):
        rows = get_trial_balance("2026-06-30", self.db_path)
        csv_path = Path(self.temp_dir.name) / "report.csv"
        json_path = Path(self.temp_dir.name) / "report.json"
        export_csv(rows, csv_path)
        export_json(rows, json_path)
        with csv_path.open(newline="", encoding="utf-8") as handle:
            csv_rows = list(csv.DictReader(handle))
        json_rows = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(len(csv_rows), len(rows))
        self.assertEqual(len(json_rows), len(rows))


if __name__ == "__main__":
    unittest.main()
