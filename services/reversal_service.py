from database.db import get_connection
from services.journal_service import create_journal_entry, next_voucher_number


def create_reversal_draft(entry_id, db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        header = conn.execute(
            "SELECT * FROM journal_entries WHERE entry_id=?",
            (entry_id,),
        ).fetchone()
        if not header:
            raise ValueError("Journal entry does not exist.")
        if header["status"] != "POSTED":
            raise ValueError("Only posted entries can be reversed.")
        existing = conn.execute(
            "SELECT entry_id FROM journal_entries WHERE reversal_of_entry_id=?",
            (entry_id,),
        ).fetchone()
        if existing:
            raise ValueError("This entry has already been reversed.")

        lines = conn.execute("""
            SELECT account_id, party_id, description, debit_paisa, credit_paisa
            FROM journal_entry_lines
            WHERE entry_id=?
            ORDER BY line_id
        """, (entry_id,)).fetchall()
    finally:
        conn.close()

    reversal_lines = [{
        "account_id": line["account_id"],
        "party_id": line["party_id"],
        "description": line["description"],
        "debit_paisa": line["credit_paisa"],
        "credit_paisa": line["debit_paisa"],
    } for line in lines]
    voucher = next_voucher_number(header["entry_type_id"], header["entry_date"], db_path)
    return create_journal_entry(
        voucher,
        header["entry_date"],
        header["period_id"],
        header["entry_type_id"],
        f"Reversal of {header['voucher_number']}",
        reversal_lines,
        reference_number=header["reference_number"],
        reversal_of_entry_id=entry_id,
        db_path=db_path,
    )
