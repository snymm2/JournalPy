from database.db import get_connection


def create_journal_entry(
    voucher_number,
    entry_date,
    period_id,
    entry_type_id,
    narration,
    lines,
    reference_number=None,
    reversal_of_entry_id=None,
):
    """
    Create a draft journal entry and its lines.

    Each line is a dict with:
      account_id, debit_paisa, credit_paisa
      optional party_id, description
    """
    if len(lines) < 2:
        raise ValueError("A journal entry must contain at least two lines.")

    total_debit = sum(int(line.get("debit_paisa", 0)) for line in lines)
    total_credit = sum(int(line.get("credit_paisa", 0)) for line in lines)

    if total_debit <= 0 or total_debit != total_credit:
        raise ValueError("Journal entry must have equal, non-zero debit and credit totals.")

    conn = get_connection()
    try:
        with conn:
            cursor = conn.execute("""
                INSERT INTO journal_entries (
                    voucher_number, entry_date, period_id, entry_type_id,
                    reversal_of_entry_id, narration, reference_number, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'DRAFT')
            """, (
                voucher_number, entry_date, period_id, entry_type_id,
                reversal_of_entry_id, narration, reference_number
            ))
            entry_id = cursor.lastrowid

            for line in lines:
                debit = int(line.get("debit_paisa", 0))
                credit = int(line.get("credit_paisa", 0))
                if debit < 0 or credit < 0 or (debit > 0) == (credit > 0):
                    raise ValueError("Each line must have either a positive debit or a positive credit.")

                conn.execute("""
                    INSERT INTO journal_entry_lines (
                        entry_id, account_id, party_id, description,
                        debit_paisa, credit_paisa
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    entry_id,
                    line["account_id"],
                    line.get("party_id"),
                    line.get("description"),
                    debit,
                    credit,
                ))

        return entry_id
    finally:
        conn.close()


def post_journal_entry(entry_id):
    """Post a draft; database triggers perform final validation."""
    conn = get_connection()
    try:
        with conn:
            cursor = conn.execute("""
                UPDATE journal_entries
                SET status = 'POSTED',
                    updated_at = CURRENT_TIMESTAMP
                WHERE entry_id = ? AND status = 'DRAFT'
            """, (entry_id,))

            if cursor.rowcount != 1:
                raise ValueError("Entry does not exist or is not a draft.")
    finally:
        conn.close()
