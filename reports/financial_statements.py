from database.db import get_connection


def get_profit_and_loss(start_date=None, end_date=None, db_path=None):
    clauses = ["je.status='POSTED'", "a.account_type IN ('INCOME','EXPENSE')"]
    params = []
    if start_date:
        clauses.append("je.entry_date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("je.entry_date <= ?")
        params.append(end_date)

    conn = get_connection(db_path) if db_path else get_connection()
    try:
        rows = conn.execute(f"""
            SELECT a.account_id, a.account_code, a.account_name, a.account_type,
                   COALESCE(SUM(l.debit_paisa), 0) AS debit_paisa,
                   COALESCE(SUM(l.credit_paisa), 0) AS credit_paisa,
                   COALESCE(SUM(l.credit_paisa - l.debit_paisa), 0) AS income_statement_paisa
            FROM accounts a
            JOIN journal_entry_lines l ON l.account_id=a.account_id
            JOIN journal_entries je ON je.entry_id=l.entry_id
            WHERE {' AND '.join(clauses)}
            GROUP BY a.account_id
            ORDER BY a.account_code
        """, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_balance_sheet(as_of_date=None, db_path=None):
    clauses = ["je.status='POSTED'", "a.account_type IN ('ASSET','LIABILITY','EQUITY')"]
    params = []
    if as_of_date:
        clauses.append("je.entry_date <= ?")
        params.append(as_of_date)

    conn = get_connection(db_path) if db_path else get_connection()
    try:
        rows = conn.execute(f"""
            SELECT a.account_id, a.account_code, a.account_name, a.account_type,
                   COALESCE(SUM(l.debit_paisa), 0) AS debit_paisa,
                   COALESCE(SUM(l.credit_paisa), 0) AS credit_paisa,
                   COALESCE(SUM(l.debit_paisa - l.credit_paisa), 0) AS net_paisa
            FROM accounts a
            JOIN journal_entry_lines l ON l.account_id=a.account_id
            JOIN journal_entries je ON je.entry_id=l.entry_id
            WHERE {' AND '.join(clauses)}
            GROUP BY a.account_id
            ORDER BY a.account_type, a.account_code
        """, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_party_subledger_summary(role_type=None, as_of_date=None, db_path=None):
    clauses = ["je.status='POSTED'"]
    params = []
    if as_of_date:
        clauses.append("je.entry_date <= ?")
        params.append(as_of_date)
    role_clause = ""
    if role_type:
        role_clause = "AND pr.role_type = ?"
        params.append(role_type)

    conn = get_connection(db_path) if db_path else get_connection()
    try:
        rows = conn.execute(f"""
            SELECT p.party_id, p.party_code, p.party_name,
                   GROUP_CONCAT(DISTINCT pr.role_type) AS roles,
                   COALESCE(SUM(l.debit_paisa), 0) AS debit_paisa,
                   COALESCE(SUM(l.credit_paisa), 0) AS credit_paisa,
                   COALESCE(SUM(l.debit_paisa - l.credit_paisa), 0) AS net_paisa
            FROM parties p
            JOIN party_roles pr ON pr.party_id=p.party_id
            JOIN journal_entry_lines l ON l.party_id=p.party_id
            JOIN journal_entries je ON je.entry_id=l.entry_id
            WHERE {' AND '.join(clauses)} {role_clause}
            GROUP BY p.party_id
            ORDER BY p.party_name
        """, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()
