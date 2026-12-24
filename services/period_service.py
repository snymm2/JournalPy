from database.db import get_connection


def close_period(period_id, db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        with conn:
            period = conn.execute(
                "SELECT period_id, status FROM accounting_periods WHERE period_id=?",
                (period_id,),
            ).fetchone()
            if not period:
                raise ValueError("Accounting period does not exist.")
            if period["status"] == "CLOSED":
                return
            drafts = conn.execute(
                "SELECT COUNT(*) AS count FROM journal_entries WHERE period_id=? AND status='DRAFT'",
                (period_id,),
            ).fetchone()
            if drafts["count"]:
                raise ValueError("Close draft entries before closing the period.")
            conn.execute(
                "UPDATE accounting_periods SET status='CLOSED' WHERE period_id=?",
                (period_id,),
            )
    finally:
        conn.close()


def reopen_period(period_id, db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        with conn:
            period = conn.execute("""
                SELECT p.period_id, p.status, f.status AS fiscal_status
                FROM accounting_periods p
                JOIN fiscal_years f ON f.fiscal_year_id=p.fiscal_year_id
                WHERE p.period_id=?
            """, (period_id,)).fetchone()
            if not period:
                raise ValueError("Accounting period does not exist.")
            if period["fiscal_status"] != "OPEN":
                raise ValueError("Open the fiscal year before reopening a period.")
            conn.execute(
                "UPDATE accounting_periods SET status='OPEN' WHERE period_id=?",
                (period_id,),
            )
    finally:
        conn.close()


def close_fiscal_year(fiscal_year_id, db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        with conn:
            year = conn.execute(
                "SELECT fiscal_year_id, status FROM fiscal_years WHERE fiscal_year_id=?",
                (fiscal_year_id,),
            ).fetchone()
            if not year:
                raise ValueError("Fiscal year does not exist.")
            open_periods = conn.execute(
                "SELECT period_id FROM accounting_periods WHERE fiscal_year_id=? AND status='OPEN'",
                (fiscal_year_id,),
            ).fetchall()
            if open_periods:
                raise ValueError("Close all accounting periods before closing the fiscal year.")
            conn.execute(
                "UPDATE fiscal_years SET status='CLOSED' WHERE fiscal_year_id=?",
                (fiscal_year_id,),
            )
    finally:
        conn.close()


def reopen_fiscal_year(fiscal_year_id, db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        with conn:
            year = conn.execute(
                "SELECT fiscal_year_id FROM fiscal_years WHERE fiscal_year_id=?",
                (fiscal_year_id,),
            ).fetchone()
            if not year:
                raise ValueError("Fiscal year does not exist.")
            conn.execute(
                "UPDATE fiscal_years SET status='OPEN' WHERE fiscal_year_id=?",
                (fiscal_year_id,),
            )
    finally:
        conn.close()
