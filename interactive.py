import argparse
from pathlib import Path

from database.db import initialize_database, get_connection
from database.seed import seed_database, seed_settings
from services.journal_service import create_journal_entry, post_journal_entry
from reports.trial_balance import get_trial_balance, print_trial_balance


def command_init(_args):
    initialize_database()
    print("Database initialized.")


def command_seed(_args):
    seed_database()
    print("Starter records inserted (where missing).")


def command_accounts(_args):
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT account_code, account_name, account_type, is_postable, is_active
            FROM accounts
            ORDER BY account_code
        """).fetchall()

    if not rows:
        print("No accounts found. Run: python main.py seed")
        return

    print(f"{'CODE':<10} {'ACCOUNT':<32} {'TYPE':<12} {'POSTABLE':<10} ACTIVE")
    for row in rows:
        print(
            f"{row['account_code']:<10} {row['account_name']:<32} "
            f"{row['account_type']:<12} {row['is_postable']:<10} {row['is_active']}"
        )


def command_demo(_args):
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT entry_id FROM journal_entries WHERE voucher_number = ?",
            ("DEMO-JV-001",),
        ).fetchone()
        if existing:
            print("Demo voucher already exists; nothing created.")
            return

        period = conn.execute("""
            SELECT period_id
            FROM accounting_periods
            WHERE start_date <= ? AND end_date >= ? AND status = 'OPEN'
            LIMIT 1
        """, ("2026-12-11", "2026-12-11")).fetchone()

        if not period:
            raise RuntimeError(
                "No open accounting period contains 2026-12-11. "
                "Edit the sample period in accounting/seed.py or the demo date."
            )

        entry_type = conn.execute("""
            SELECT entry_type_id
            FROM journal_entry_types
            WHERE type_name = 'Journal Voucher'
        """).fetchone()

        accounts = {
            row["account_code"]: row["account_id"]
            for row in conn.execute(
                "SELECT account_id, account_code FROM accounts"
            ).fetchall()
        }

    entry_id = create_journal_entry(
        voucher_number="DEMO-JV-001",
        entry_date="2026-12-11",
        period_id=period["period_id"],
        entry_type_id=entry_type["entry_type_id"],
        narration="Example: record an expense paid in cash",
        lines=[
            {
                "account_id": accounts["5001"],
                "description": "Example expense",
                "debit_paisa": 250000,
                "credit_paisa": 0,
            },
            {
                "account_id": accounts["1001"],
                "description": "Cash payment",
                "debit_paisa": 0,
                "credit_paisa": 250000,
            },
        ],
    )
    post_journal_entry(entry_id)
    print(f"Created and posted demo entry #{entry_id}.")


def command_trial_balance(args):
    rows = get_trial_balance(args.as_of_date)
    print_trial_balance(rows)


def configure_organization_settings():
    while True:

        print("Commands:")
        print("1. Current Status")
        print("2. Edit Information")
        print("x. Exit")

        org_choice = int(input("Your Command:"))

        match org_choice:
            case 1:
                print("Current State:")
                with get_connection() as conn:
                    res = conn.execute("SELECT * FROM organization_settings")
                    old_values = dict(res.fetchone())
                    for k, v in old_values.items():
                        print(f"{k} = {v}")
            case 2:
                print("Enter new values (leave blank to keep current):")
                organization_name = input("Organization Name: ")
                if (organization_name.strip() == ""):
                    organization_name = old_values["organization_name"]

                pan_number = input("PAN Number: ")
                if (pan_number.strip() == ""):
                    pan_number = old_values["pan_number"]

                address = input("Address: ")
                if (address.strip() == ""):
                    address = old_values["address"]

                phone = input("Phone: ")
                if (phone.strip() == ""):
                    phone = old_values["phone"]

                email = input("Email Address: ")
                if (email.strip() == ""):
                    email = old_values["email"]

                currency_code = input("Currency Code: ")
                if (currency_code.strip() == ""):
                    currency_code = old_values["currency_code"]

                with get_connection() as conn:
                    res = conn.execute("""
                        UPDATE organization_settings
                        SET organization_name = ?, pan_number = ?, address = ?, phone = ?, email = ?, currency_code = ?
                        WHERE organization_id = 1""",
                        (organization_name, pan_number, address, phone, email, currency_code,))
            case _:
                break


def print_accounts_info():
    print("Current Accounts Info:")
    with get_connection() as conn:
        cursor = conn.execute("SELECT account_code, account_name, account_type FROM accounts")
        rows = cursor.fetchall()
        headers = [desc[0] for desc in cursor.description]

        all_data = [headers] + [list(map(str, row)) for row in rows]
        col_widths = [max(len(item) for item in col) for col in zip(*all_data)]

        row_format = " | ".join(f"{{:<{width}}}" for width in col_widths)
        print(row_format.format(*headers))

        print("-+-".join("-" * width for width in col_widths))
        for row in rows:
            print(row_format.format(*map(str, row)))


def get_valid_string(prompt: str) -> str:
    while True:
        raw = input(prompt).strip()
        if not raw:
            print("Invalid Input. Try Again.")
            continue
        return raw


def get_account_id_from_name():
    while True:
        parent_account_name = input("Account Name: ")
        with get_connection() as conn:
            account_id = conn.execute("""SELECT account_id FROM accounts WHERE account_name = ?""", (parent_account_name,)).fetchone()
            if (account_id is None):
                print("Account Not Found. Try Again.")
                continue

            return account_id['account_id']


def get_parent_id_from_name():
    while True:
        parent_account_name = input("Parent Account Name: ")
        with get_connection() as conn:
            parent_account_id = conn.execute("""SELECT account_id FROM accounts WHERE account_name = ?""", (parent_account_name,)).fetchone()
            if (parent_account_id is None):
                print("Parent Account Not Found. Try Again.")
                continue

            return parent_account_id['account_id']


def create_new_account():
    print("Enter the New Account Information:")
    account_code = get_valid_string("Account Code: ")
    account_name = get_valid_string("Account Name: ")
    account_type = get_valid_string("Account Type: ")

    parent_account_id = get_parent_id_from_name()

    description = input("Description: ").strip()
    if not description:
        description = None

    is_active = input("Active (Yes/No): ").strip().lower()
    if (is_active in ['no', 'n']):
        is_active_int = 0
    else:
        is_active_int = 1

    is_postable = input("Postable (Yes/No): ").strip().lower()
    if (is_postable in ['no', 'n']):
        is_postable_int = 0
    else:
        is_postable_int = 1

    with get_connection() as conn:
        conn.execute("""    INSERT OR IGNORE INTO accounts
                            (account_code, account_name, account_type, parent_account_id, description, is_active, is_postable)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                        """, (account_code, account_name, account_type, parent_account_id, description, is_active_int, is_postable_int))


def edit_old_account():
    account_id = get_account_id_from_name()

    with get_connection() as conn:
        old_account_info = conn.execute("""SELECT * FROM accounts WHERE account_id = ?""", (account_id,)).fetchone()

    print("Enter the New Account Information (leave blank to keep current):")
    account_code = input("Account Code: ").strip()
    if (not account_code):
        account_code = old_account_info['account_code']

    account_name = input("Account Name: ").strip()
    if (not account_name):
        account_name = old_account_info['account_name']

    account_type = input("Account Type: ").strip()
    if (not account_type):
        account_type = old_account_info['account_type']

    parent_account_id = get_parent_id_from_name()

    description = input("Description: ").strip()
    if not description:
        description = old_account_info['description']

    is_active = input("Active (Yes/No): ").strip().lower()
    if (is_active in ['no', 'n']):
        is_active_int = 0
    else:
        is_active_int = 1

    is_postable = input("Postable (Yes/No): ").strip().lower()
    if (is_postable in ['no', 'n']):
        is_postable_int = 0
    else:
        is_postable_int = 1

    with get_connection() as conn:
        conn.execute("""    UPDATE accounts
                            SET account_code = ?, account_name = ?, account_type = ?, parent_account_id = ?, description = ?, is_active = ?, is_postable = ?
                            WHERE account_id = ?
                        """, (account_code, account_name, account_type, parent_account_id, description, is_active_int, is_postable_int, account_id))


def configure_accounts():
    while True:
    
            print("Commands:")
            print("1. See All Accounts")
            print("2. Create New Account")
            print("3. Edit Old Account")
            print("x. Exit")
    
            org_choice = int(input("Your Command:"))
    
            match org_choice:
                case 1:
                    print_accounts_info()
                case 2:
                    create_new_account()
                case 3:
                    edit_old_account()
                case _:
                    break

def main():
    seed_settings()
    print("Database Initialized Successfully.")

    while True:
        print("List of Commands:")
        print("1. Configure Organization Settings")
        print("2. Configure Table of Accounts")
        print("3. Configure Fiscal Years")
        print("4. Configure Accounting Periods")

        user_input = int(input("Choose Command: "))
        match user_input:
            case 1:
                configure_organization_settings()
            case 2:
                configure_accounts()
            case _:
                break
    

if __name__ == "__main__":
    main()
