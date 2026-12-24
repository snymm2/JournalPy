import tempfile
import unittest
from pathlib import Path

from database.db import get_connection, initialize_database
from database.seed import seed_demo_data


class DemoSeedTests(unittest.TestCase):
    def test_demo_entries_use_varied_entry_types(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "seeds.db"
            initialize_database(db_path)
            conn = get_connection(db_path)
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
                    VALUES (?, 'December 2026', '2026-12-01', '2026-12-31')
                """, (fiscal_year_id,))
                conn.executemany("""
                    INSERT INTO journal_entry_types (type_name, voucher_prefix)
                    VALUES (?, ?)
                """, [
                    ("Journal Voucher", "JV"),
                    ("Cash Receipt", "CR"),
                    ("Cash Payment", "CP"),
                    ("Bank Receipt", "BR"),
                    ("Bank Payment", "BP"),
                    ("Opening Entry", "OB"),
                ])
                conn.executemany("""
                    INSERT INTO accounts
                    (account_code, account_name, account_type)
                    VALUES (?, ?, ?)
                """, [
                    ("1001", "Cash", "ASSET"),
                    ("1002", "Bank", "ASSET"),
                    ("1101", "Accounts Receivable", "ASSET"),
                    ("2001", "Accounts Payable", "LIABILITY"),
                    ("2003", "Payroll Payable", "LIABILITY"),
                    ("3001", "Owner Capital", "EQUITY"),
                    ("4001", "Sales", "INCOME"),
                    ("4002", "Service Revenue", "INCOME"),
                    ("4501", "Purchases", "EXPENSE"),
                    ("5001", "General Expense", "EXPENSE"),
                    ("5002", "Salary Expense", "EXPENSE"),
                ])
                seed_demo_data(conn, 6)

            types = [
                row["type_name"]
                for row in conn.execute("""
                    SELECT jet.type_name
                    FROM journal_entries je
                    JOIN journal_entry_types jet ON jet.entry_type_id=je.entry_type_id
                    GROUP BY jet.type_name
                """).fetchall()
            ]
            customer_id = conn.execute(
                "SELECT party_id FROM parties WHERE party_code='CUST-001'"
            ).fetchone()["party_id"]
            receivable_id = conn.execute(
                "SELECT account_id FROM accounts WHERE account_code='1101'"
            ).fetchone()["account_id"]
            customer_lines = conn.execute("""
                SELECT COUNT(*) AS count
                FROM journal_entry_lines
                WHERE party_id=? AND account_id=?
            """, (customer_id, receivable_id)).fetchone()["count"]
            sales_lines = conn.execute("""
                SELECT COUNT(*) AS count
                FROM journal_entry_lines
                WHERE party_id=? AND account_id=(
                    SELECT account_id FROM accounts WHERE account_code='4001'
                )
            """, (customer_id,)).fetchone()["count"]
            conn.close()
            self.assertGreaterEqual(len(types), 5)
            self.assertGreater(customer_lines, 0)
            self.assertEqual(sales_lines, 0)


if __name__ == "__main__":
    unittest.main()
