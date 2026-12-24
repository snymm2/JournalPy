from database.db import get_connection


def create_party(party_name, party_type, party_code=None, phone=None, email=None,
                 address=None, roles=None, db_path=None):
    if party_type not in ("INDIVIDUAL", "ORGANIZATION"):
        raise ValueError("party_type must be INDIVIDUAL or ORGANIZATION.")

    conn = get_connection(db_path) if db_path else get_connection()
    try:
        with conn:
            cursor = conn.execute("""
                INSERT INTO parties
                (party_code, party_name, party_type, phone, email, address)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (party_code, party_name, party_type, phone, email, address))
            party_id = cursor.lastrowid
            for role in roles or []:
                if role not in ("CUSTOMER", "SUPPLIER", "EMPLOYEE", "OTHER"):
                    raise ValueError(f"Invalid party role: {role}")
                conn.execute(
                    "INSERT OR IGNORE INTO party_roles (party_id, role_type) VALUES (?, ?)",
                    (party_id, role),
                )
            return party_id
    finally:
        conn.close()


def list_parties(db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        rows = conn.execute("""
            SELECT p.*, GROUP_CONCAT(pr.role_type, ', ') AS roles
            FROM parties p
            LEFT JOIN party_roles pr ON pr.party_id = p.party_id
            GROUP BY p.party_id
            ORDER BY p.party_name
        """).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def update_party(party_id, party_name, party_type, party_code=None, phone=None,
                 email=None, address=None, is_active=1, roles=None, db_path=None):
    if party_type not in ("INDIVIDUAL", "ORGANIZATION"):
        raise ValueError("party_type must be INDIVIDUAL or ORGANIZATION.")

    conn = get_connection(db_path) if db_path else get_connection()
    try:
        with conn:
            cursor = conn.execute("""
                UPDATE parties
                SET party_code=?, party_name=?, party_type=?, phone=?, email=?,
                    address=?, is_active=?
                WHERE party_id=?
            """, (party_code, party_name, party_type, phone, email, address,
                  is_active, party_id))
            if cursor.rowcount != 1:
                raise ValueError("Party does not exist.")
            conn.execute("DELETE FROM party_roles WHERE party_id=?", (party_id,))
            for role in roles or []:
                if role not in ("CUSTOMER", "SUPPLIER", "EMPLOYEE", "OTHER"):
                    raise ValueError(f"Invalid party role: {role}")
                conn.execute(
                    "INSERT OR IGNORE INTO party_roles (party_id, role_type) VALUES (?, ?)",
                    (party_id, role),
                )
    finally:
        conn.close()


def get_party_transactions(party_id, start_date=None, end_date=None, account_id=None,
                           db_path=None, role_type=None):
    clauses = ["je.status = 'POSTED'", "l.party_id = ?"]
    params = [party_id]
    if start_date:
        clauses.append("je.entry_date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("je.entry_date <= ?")
        params.append(end_date)
    if account_id:
        clauses.append("l.account_id = ?")
        params.append(account_id)

    conn = get_connection(db_path) if db_path else get_connection()
    try:
        rows = conn.execute(f"""
            SELECT je.entry_date, je.voucher_number, je.narration,
                   a.account_id, a.account_code, a.account_name, l.description,
                   l.debit_paisa, l.credit_paisa
            FROM journal_entry_lines l
            JOIN journal_entries je ON je.entry_id = l.entry_id
            JOIN accounts a ON a.account_id = l.account_id
            WHERE {' AND '.join(clauses)}
            ORDER BY je.entry_date, je.entry_id, l.line_id
        """, params).fetchall()

        transactions = []
        running_paisa = 0
        for row in rows:
            item = dict(row)
            transaction_roles = []
            party_roles = conn.execute(
                "SELECT role_type FROM party_roles WHERE party_id=?",
                (party_id,),
            ).fetchall()
            for party_role in party_roles:
                role = party_role["role_type"]
                override = conn.execute("""
                    SELECT account_id FROM party_control_overrides
                    WHERE party_id=? AND role_type=?
                """, (party_id, role)).fetchone()
                if override:
                    control_account_id = override["account_id"]
                else:
                    mapping = conn.execute("""
                        SELECT account_id FROM party_control_mappings
                        WHERE role_type=? AND is_active=1
                    """, (role,)).fetchone()
                    control_account_id = mapping["account_id"] if mapping else None
                if control_account_id == item["account_id"]:
                    transaction_roles.append(role)
            item["roles"] = ", ".join(transaction_roles)
            if role_type and role_type not in transaction_roles:
                continue
            running_paisa += item["debit_paisa"] - item["credit_paisa"]
            item["running_paisa"] = running_paisa
            transactions.append(item)
        return transactions
    finally:
        conn.close()
