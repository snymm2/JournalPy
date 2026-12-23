from database.db import get_connection


def get_trial_balance(as_of_date, db_path=None):
    """
    Return account balances as of a date.
    Only posted journal entries are included.
    """
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        rows = conn.execute("""
            SELECT
                a.account_id,
                a.account_code,
                a.account_name,
                a.account_type,
                COALESCE(SUM(l.debit_paisa), 0) AS total_debit,
                COALESCE(SUM(l.credit_paisa), 0) AS total_credit,
                COALESCE(SUM(l.debit_paisa - l.credit_paisa), 0) AS net_balance
            FROM accounts a
            JOIN journal_entry_lines l ON l.account_id = a.account_id
            JOIN journal_entries je ON je.entry_id = l.entry_id
            WHERE je.status = 'POSTED'
              AND je.entry_date <= ?
            GROUP BY a.account_id
            ORDER BY a.account_code
        """, (as_of_date,)).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def print_trial_balance(rows):
    print(f"{'CODE':<10} {'ACCOUNT':<30} {'DEBIT (NPR)':>16} {'CREDIT (NPR)':>16}")
    print("-" * 76)

    total_debit = 0
    total_credit = 0

    for row in rows:
        net = row["net_balance"]
        debit = max(net, 0)
        credit = max(-net, 0)
        total_debit += debit
        total_credit += credit

        print(
            f"{row['account_code']:<10} "
            f"{row['account_name']:<30} "
            f"{debit / 100:>16,.2f} "
            f"{credit / 100:>16,.2f}"
        )

    print("-" * 76)
    print(f"{'TOTAL':<10} {'':<30} {total_debit / 100:>16,.2f} {total_credit / 100:>16,.2f}")
    print(f"\nDifference: NPR {abs(total_debit - total_credit) / 100:,.2f}")
