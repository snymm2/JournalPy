from database.db import get_connection, initialize_database, clear_database

import datetime
import calendar


SAMPLE_ACCOUNTS = [
    ("1000", "Assets", "ASSET", None, 0),
    ("1001", "Cash in Hand", "ASSET", "1000", 1),
    ("1002", "Bank Account", "ASSET", "1000", 1),
    ("1003", "Petty Cash", "ASSET", "1000", 1),
    ("1004", "Inventory", "ASSET", "1000", 1),
    ("1005", "Prepaid Expenses", "ASSET", "1000", 1),
    ("1006", "Staff and Other Advances", "ASSET", "1000", 1),
    ("1100", "Fixed Assets", "ASSET", "1000", 0),
    ("1101", "Accounts Receivable", "ASSET", "1000", 1),
    ("1102", "Property, Plant and Equipment", "ASSET", "1100", 1),
    ("1103", "Vehicles", "ASSET", "1100", 1),
    ("1104", "Furniture and Fixtures", "ASSET", "1100", 1),
    ("1105", "Computer Equipment", "ASSET", "1100", 1),
    ("1190", "Accumulated Depreciation", "ASSET", "1100", 1),
    ("2000", "Liabilities", "LIABILITY", None, 0),
    ("2001", "Accounts Payable", "LIABILITY", "2000", 1),
    ("2002", "Accrued Expenses", "LIABILITY", "2000", 1),
    ("2003", "Payroll Payable", "LIABILITY", "2000", 1),
    ("2004", "Tax Payable", "LIABILITY", "2000", 1),
    ("2005", "VAT/Sales Tax Payable", "LIABILITY", "2000", 1),
    ("2006", "Short-Term Loans", "LIABILITY", "2000", 1),
    ("2007", "Long-Term Loans", "LIABILITY", "2000", 1),
    ("2008", "Credit Card Payable", "LIABILITY", "2000", 1),
    ("3000", "Equity", "EQUITY", None, 0),
    ("3001", "Owner's Capital", "EQUITY", "3000", 1),
    ("3002", "Share Capital", "EQUITY", "3000", 1),
    ("3003", "Retained Earnings", "EQUITY", "3000", 1),
    ("3004", "Current-Year Earnings", "EQUITY", "3000", 1),
    ("3005", "Drawings/Dividends", "EQUITY", "3000", 1),
    ("3006", "Opening Balance Equity", "EQUITY", "3000", 1),
    ("4000", "Income", "INCOME", None, 0),
    ("4001", "Sales Revenue", "INCOME", "4000", 1),
    ("4002", "Service Revenue", "INCOME", "4000", 1),
    ("4003", "Sales Returns and Discounts", "INCOME", "4000", 1),
    ("4004", "Other Income", "INCOME", "4000", 1),
    ("4005", "Interest Income", "INCOME", "4000", 1),
    ("4006", "Foreign Exchange Gain", "INCOME", "4000", 1),
    ("4500", "Cost of Sales", "EXPENSE", None, 0),
    ("4501", "Purchases and Materials", "EXPENSE", "4500", 1),
    ("4502", "Direct Labor", "EXPENSE", "4500", 1),
    ("4503", "Freight-In", "EXPENSE", "4500", 1),
    ("4504", "Direct Expenses", "EXPENSE", "4500", 1),
    ("5000", "Expenses", "EXPENSE", None, 0),
    ("5001", "General Expense", "EXPENSE", "5000", 1),
    ("5002", "Salary Expense", "EXPENSE", "5000", 1),
    ("5003", "Rent Expense", "EXPENSE", "5000", 1),
    ("5004", "Utilities", "EXPENSE", "5000", 1),
    ("5005", "Office Supplies", "EXPENSE", "5000", 1),
    ("5006", "Repairs and Maintenance", "EXPENSE", "5000", 1),
    ("5007", "Professional Fees", "EXPENSE", "5000", 1),
    ("5008", "Insurance", "EXPENSE", "5000", 1),
    ("5009", "Advertising", "EXPENSE", "5000", 1),
    ("5010", "Travel Expense", "EXPENSE", "5000", 1),
    ("5011", "Bank Charges", "EXPENSE", "5000", 1),
    ("5012", "Depreciation Expense", "EXPENSE", "5000", 1),
    ("5013", "Bad Debt Expense", "EXPENSE", "5000", 1),
    ("5014", "Interest Expense", "EXPENSE", "5000", 1),
    ("5015", "Foreign Exchange Loss", "EXPENSE", "5000", 1),
]

SAMPLE_TYPES = [
    ("Journal Voucher", "JV", "General journal transaction"),
    ("Cash Receipt", "CR", "Cash received"),
    ("Cash Payment", "CP", "Cash paid"),
    ("Bank Receipt", "BR", "Money received through bank"),
    ("Bank Payment", "BP", "Money paid through bank"),
    ("Opening Entry", "OB", "Opening balances"),
]


def seed_database(demo_entries=0, reset=False):
    if reset:
        clear_database()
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

            period_exists = conn.execute("""
                SELECT 1 FROM accounting_periods
                WHERE fiscal_year_id=? AND period_name='December 2026'
            """, (fy["fiscal_year_id"],)).fetchone()
            if not period_exists:
                conn.execute("""
                    INSERT INTO accounting_periods
                    (fiscal_year_id, period_name, start_date, end_date, status)
                    VALUES (?, 'December 2026', '2026-12-01', '2026-12-31', 'OPEN')
                """, (fy["fiscal_year_id"],))

            if demo_entries:
                seed_demo_data(conn, int(demo_entries))
            seed_control_mappings(conn)
    finally:
        conn.close()


def seed_control_mappings(conn):
    payable = conn.execute(
        "SELECT account_id FROM accounts WHERE account_code='2001'"
    ).fetchone()
    receivable = conn.execute("""
        SELECT account_id FROM accounts
        WHERE account_code='1101'
    """).fetchone()
    if payable:
        conn.execute("""
            INSERT OR IGNORE INTO party_control_mappings
            (role_type, account_id, is_active) VALUES ('SUPPLIER', ?, 1)
        """, (payable["account_id"],))
    if receivable:
        conn.execute("""
            INSERT OR IGNORE INTO party_control_mappings
            (role_type, account_id, is_active) VALUES ('CUSTOMER', ?, 1)
        """, (receivable["account_id"],))


def seed_demo_data(conn, entry_count):
    """Insert deterministic, varied posted sample journals."""
    parties = [
        ("CUST-001", "Demo Customer One", "ORGANIZATION", "CUSTOMER"),
        ("CUST-002", "Demo Customer Two", "INDIVIDUAL", "CUSTOMER"),
        ("SUP-001", "Demo Supplier One", "ORGANIZATION", "SUPPLIER"),
        ("SUP-002", "Demo Supplier Two", "ORGANIZATION", "SUPPLIER"),
    ]
    party_ids = []
    for code, name, party_type, role in parties:
        conn.execute("""
            INSERT OR IGNORE INTO parties
            (party_code, party_name, party_type)
            VALUES (?, ?, ?)
        """, (code, name, party_type))
        party = conn.execute(
            "SELECT party_id FROM parties WHERE party_code=?", (code,)
        ).fetchone()
        party_ids.append(party["party_id"])
        conn.execute(
            "INSERT OR IGNORE INTO party_roles (party_id, role_type) VALUES (?, ?)",
            (party["party_id"], role),
        )

    period = conn.execute(
        "SELECT period_id FROM accounting_periods WHERE period_name='December 2026'"
    ).fetchone()
    entry_types = {
        row["type_name"]: row
        for row in conn.execute(
            "SELECT entry_type_id, type_name FROM journal_entry_types"
        ).fetchall()
    }

    def account(code):
        row = conn.execute(
            "SELECT account_id FROM accounts WHERE account_code=?", (code,)
        ).fetchone()
        if not row:
            raise ValueError(f"Seed account {code} is missing.")
        return row["account_id"]

    accounts = {
        code: account(code)
        for code in (
            "1001", "1002", "1101", "2001", "2003", "3001",
            "4001", "4002", "4501", "5001", "5002",
        )
    }
    customers = [party_id for party_id, role in zip(
        party_ids, ("CUSTOMER", "CUSTOMER", "SUPPLIER", "SUPPLIER")
    ) if role == "CUSTOMER"]
    suppliers = [party_id for party_id, role in zip(
        party_ids, ("CUSTOMER", "CUSTOMER", "SUPPLIER", "SUPPLIER")
    ) if role == "SUPPLIER"]

    for index in range(1, int(entry_count) + 1):
        voucher = f"DEMO-{index:04d}"
        exists = conn.execute(
            "SELECT 1 FROM journal_entries WHERE voucher_number=?", (voucher,)
        ).fetchone()
        if exists:
            continue
        day = ((index - 1) % 31) + 1
        amount = (1000 + (index * 137) % 10000) * 100
        template = (index - 1) % 6

        if template == 0:
            type_name = "Cash Receipt"
            narration = "Cash received against customer account"
            description = "Customer account receipt"
            lines = [
                (accounts["1001"], None, amount, 0),
                (accounts["1101"], customers[(index - 1) % len(customers)], 0, amount),
            ]
        elif template == 1:
            type_name = "Cash Payment"
            narration = "Cash paid for general operating expense"
            description = "Operating expense"
            lines = [
                (accounts["5001"], suppliers[(index - 1) % len(suppliers)], amount, 0),
                (accounts["1001"], None, 0, amount),
            ]
        elif template == 2:
            type_name = "Bank Payment"
            narration = "Purchase settled by bank"
            description = "Purchase or materials"
            lines = [
                (accounts["4501"], suppliers[(index - 1) % len(suppliers)], amount, 0),
                (accounts["1002"], None, 0, amount),
            ]
        elif template == 3:
            type_name = "Bank Receipt"
            narration = "Customer receipt through bank"
            description = "Bank receipt"
            lines = [
                (accounts["1002"], None, amount, 0),
                (accounts["1101"], customers[(index - 1) % len(customers)], 0, amount),
            ]
        elif template == 4:
            type_name = "Journal Voucher"
            narration = "Monthly payroll accrual"
            description = "Salary accrued"
            lines = [
                (accounts["5002"], None, amount, 0),
                (accounts["2003"], None, 0, amount),
            ]
        else:
            type_name = "Opening Entry"
            narration = "Opening owner capital introduced"
            description = "Opening balance"
            lines = [
                (accounts["1001"], None, amount, 0),
                (accounts["3001"], None, 0, amount),
            ]

        entry_type = entry_types[type_name]
        cursor = conn.execute("""
            INSERT INTO journal_entries
            (voucher_number, entry_date, period_id, entry_type_id, narration, status)
            VALUES (?, ?, ?, ?, ?, 'DRAFT')
        """, (
            voucher, f"2026-12-{day:02d}", period["period_id"],
            entry_type["entry_type_id"], narration,
        ))
        entry_id = cursor.lastrowid
        for account_id, party_id, debit, credit in lines:
            conn.execute("""
                INSERT INTO journal_entry_lines
                (entry_id, account_id, party_id, description, debit_paisa, credit_paisa)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (entry_id, account_id, party_id, description, debit, credit))
        conn.execute(
            "UPDATE journal_entries SET status='POSTED' WHERE entry_id=?",
            (entry_id,),
        )


def seed_settings():
    initialize_database()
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
