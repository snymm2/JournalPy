from database.db import get_connection, initialize_database, clear_database

import datetime
import calendar


SAMPLE_ACCOUNTS = [
    ("1000", "Assets", "ASSET", None, 0),
    ("1001", "Cash in Hand", "ASSET", "1000", 1),
    ("1002", "Bank Account", "ASSET", "1000", 1),
    ("2000", "Liabilities", "LIABILITY", None, 0),
    ("2001", "Accounts Payable", "LIABILITY", "2000", 1),
    ("3000", "Equity", "EQUITY", None, 0),
    ("3001", "Owner's Capital", "EQUITY", "3000", 1),
    ("4000", "Income", "INCOME", None, 0),
    ("4001", "Sales Revenue", "INCOME", "4000", 1),
    ("5000", "Expenses", "EXPENSE", None, 0),
    ("5001", "General Expense", "EXPENSE", "5000", 1),
    ("5002", "Salary Expense", "EXPENSE", "5000", 1),
    ("5003", "Rent Expense", "EXPENSE", "5000", 1),
]

SAMPLE_TYPES = [
    ("Journal Voucher", "JV", "General journal transaction"),
    ("Cash Receipt", "CR", "Cash received"),
    ("Cash Payment", "CP", "Cash paid"),
    ("Bank Receipt", "BR", "Money received through bank"),
    ("Bank Payment", "BP", "Money paid through bank"),
    ("Opening Entry", "OB", "Opening balances"),
]


def seed_database():
    initialize_database()
    conn = get_connection()
    try:
        with conn:
            # Insert parent accounts first, then children.
            for code, name, account_type, parent_code, is_postable in SAMPLE_ACCOUNTS:
                parent_id = None
                if parent_code:
                    row = conn.execute(
                        "SELECT account_id FROM accounts WHERE account_code = ?",
                        (parent_code,),
                    ).fetchone()
                    parent_id = row["account_id"] if row else None

                conn.execute("""
                    INSERT OR IGNORE INTO accounts
                    (account_code, account_name, account_type, parent_account_id, is_postable)
                    VALUES (?, ?, ?, ?, ?)
                """, (code, name, account_type, parent_id, is_postable))

            for name, prefix, description in SAMPLE_TYPES:
                conn.execute("""
                    INSERT OR IGNORE INTO journal_entry_types
                    (type_name, voucher_prefix, description)
                    VALUES (?, ?, ?)
                """, (name, prefix, description))

            # Example fiscal year and period for the demo command.
            conn.execute("""
                INSERT OR IGNORE INTO fiscal_years
                (year_name, start_date, end_date, status)
                VALUES ('2026 Demo Year', '2026-01-01', '2026-12-31', 'OPEN')
            """)
            fy = conn.execute(
                "SELECT fiscal_year_id FROM fiscal_years WHERE year_name = '2026 Demo Year'"
            ).fetchone()

            conn.execute("""
                INSERT OR IGNORE INTO accounting_periods
                (fiscal_year_id, period_name, start_date, end_date, status)
                VALUES (?, 'December 2026', '2026-12-01', '2026-12-31', 'OPEN')
            """, (fy["fiscal_year_id"],))
    finally:
        conn.close()


def seed_settings():
    clear_database()
    conn = get_connection()

    try:
        with conn:
            # Initial organization_settings seed data
            conn.execute("""
                INSERT OR IGNORE INTO organization_settings
                (organization_name, email, currency_code) 
                VALUES ('Test Company', 'hello@test.com', 'NPR')
            """)

            # Initial Fiscal Years and Accounting Periods Data
            today = datetime.date.today()
            fiscal_year_values = (str(today.year) + "Demo Year", str(today.year) + "-01-01", str(today.year) + "-12-31", 'OPEN')
            
            conn.execute("""
                INSERT OR IGNORE INTO fiscal_years
                (year_name, start_date, end_date, status)
                VALUES (?, ?, ?, ?)
            """, fiscal_year_values)

            fy = conn.execute(
                "SELECT fiscal_year_id FROM fiscal_years WHERE year_name = ?", (fiscal_year_values[0],)
            ).fetchone()

            max_days_of_month = calendar.monthrange(today.year, today.month)[1]
            accounting_period_values = (
                fy['fiscal_year_id'],
                today.strftime("%B %Y"),
                today.strftime("%Y-%m-01"),
                today.strftime("%Y-%m-") + str(max_days_of_month),
                'OPEN'
            )
            print(accounting_period_values)

            conn.execute("""
                INSERT OR IGNORE INTO accounting_periods
                (fiscal_year_id, period_name, start_date, end_date, status)
                VALUES (?, ?, ?, ?, ?)
            """, accounting_period_values)

            # Insert parent accounts first, then children.
            for code, name, account_type, parent_code, is_postable in SAMPLE_ACCOUNTS:
                parent_id = None
                if parent_code:
                    row = conn.execute(
                        "SELECT account_id FROM accounts WHERE account_code = ?",
                        (parent_code,),
                    ).fetchone()
                    parent_id = row["account_id"] if row else None

                conn.execute("""
                    INSERT OR IGNORE INTO accounts
                    (account_code, account_name, account_type, parent_account_id, is_postable)
                    VALUES (?, ?, ?, ?, ?)
                """, (code, name, account_type, parent_id, is_postable))


    finally:
        conn.close()
