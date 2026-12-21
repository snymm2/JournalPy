from database.db import get_connection


VALID_ACCOUNT_TYPES = ("ASSET", "LIABILITY", "EQUITY", "INCOME", "EXPENSE")


def list_accounts(db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        rows = conn.execute("""
            SELECT a.*, p.account_name AS parent_name
            FROM accounts a
            LEFT JOIN accounts p ON p.account_id = a.parent_account_id
            ORDER BY a.account_code
        """).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def _would_create_cycle(conn, account_id, parent_id):
    if parent_id is None:
        return False
    if account_id is not None and parent_id == account_id:
        return True

    current = parent_id
    visited = set()
    while current is not None:
        if current in visited:
            return True
        visited.add(current)
        if account_id is not None and current == account_id:
            return True
        row = conn.execute(
            "SELECT parent_account_id FROM accounts WHERE account_id = ?",
            (current,),
        ).fetchone()
        current = row["parent_account_id"] if row else None
    return False


def create_account(account_code, account_name, account_type, parent_account_id=None,
                   description=None, is_active=1, is_postable=1, db_path=None):
    if account_type not in VALID_ACCOUNT_TYPES:
        raise ValueError("Invalid account type.")

    conn = get_connection(db_path) if db_path else get_connection()
    try:
        with conn:
            if _would_create_cycle(conn, None, parent_account_id):
                raise ValueError("Parent account would create a cycle.")
            cursor = conn.execute("""
                INSERT INTO accounts
                (account_code, account_name, account_type, parent_account_id,
                 description, is_active, is_postable)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (account_code, account_name, account_type, parent_account_id,
                  description, is_active, is_postable))
            return cursor.lastrowid
    finally:
        conn.close()


def update_account(account_id, account_code, account_name, account_type, parent_account_id=None,
                   description=None, is_active=1, is_postable=1, db_path=None):
    if account_type not in VALID_ACCOUNT_TYPES:
        raise ValueError("Invalid account type.")

    conn = get_connection(db_path) if db_path else get_connection()
    try:
        with conn:
            if _would_create_cycle(conn, account_id, parent_account_id):
                raise ValueError("Parent account would create a cycle.")
            cursor = conn.execute("""
                UPDATE accounts
                SET account_code=?, account_name=?, account_type=?, parent_account_id=?,
                    description=?, is_active=?, is_postable=?
                WHERE account_id=?
            """, (account_code, account_name, account_type, parent_account_id,
                  description, is_active, is_postable, account_id))
            if cursor.rowcount != 1:
                raise ValueError("Account does not exist.")
    finally:
        conn.close()
