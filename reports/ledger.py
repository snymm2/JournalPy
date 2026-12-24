from database.db import get_connection


def get_account_ledger(account_id, start_date=None, end_date=None, db_path=None):
    clauses = ["je.status = 'POSTED'", "l.account_id = ?"]
    params = [account_id]
    if start_date:
        clauses.append("je.entry_date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("je.entry_date <= ?")
        params.append(end_date)

    conn = get_connection(db_path) if db_path else get_connection()
    try:
        rows = conn.execute(f"""
            SELECT je.entry_id, je.entry_date, je.voucher_number,
                   a.account_id AS ledger_account_id,
                   a.account_code AS ledger_account_code,
                   a.account_name AS ledger_account_name,
                   l.description, l.debit_paisa, l.credit_paisa,
                   p.party_id, p.party_name
            FROM journal_entry_lines l
            JOIN journal_entries je ON je.entry_id = l.entry_id
            JOIN accounts a ON a.account_id = l.account_id
            LEFT JOIN parties p ON p.party_id = l.party_id
            WHERE {' AND '.join(clauses)}
            ORDER BY je.entry_date, je.entry_id, l.line_id
        """, params).fetchall()

        ledger = []
        running_paisa = 0
        for row in rows:
            item = dict(row)
            counterpart = conn.execute("""
                SELECT DISTINCT a.account_id, a.account_code, a.account_name
                FROM journal_entry_lines counterpart_line
                JOIN accounts a ON a.account_id=counterpart_line.account_id
                WHERE counterpart_line.entry_id=?
                  AND counterpart_line.account_id<>?
                ORDER BY a.account_code
            """, (item["entry_id"], account_id)).fetchall()
            item["counterpart_account_name"] = ", ".join(
                r["account_name"] for r in counterpart
            )
            item["counterpart_account_code"] = ", ".join(
                r["account_code"] for r in counterpart
            )
            running_paisa += item["debit_paisa"] - item["credit_paisa"]
            item["running_paisa"] = running_paisa
            ledger.append(item)
        return ledger
    finally:
        conn.close()
