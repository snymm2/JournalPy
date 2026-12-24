from database.db import get_connection
import re


def next_voucher_number(entry_type_id, entry_date, db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        entry_type = conn.execute(
            "SELECT voucher_prefix FROM journal_entry_types WHERE entry_type_id=?",
            (entry_type_id,),
        ).fetchone()
        if not entry_type:
            raise ValueError("Entry type does not exist.")

        year = str(entry_date)[:4]
        prefix = f"{entry_type['voucher_prefix']}-{year}-"
        rows = conn.execute(
            "SELECT voucher_number FROM journal_entries WHERE voucher_number LIKE ?",
            (prefix + "%",),
        ).fetchall()
        highest = 0
        pattern = re.compile(rf"^{re.escape(prefix)}(\d{{6,}})$")
        for row in rows:
            match = pattern.match(row["voucher_number"] or "")
            if match:
                highest = max(highest, int(match.group(1)))
        return f"{prefix}{highest + 1:06d}"
    finally:
        conn.close()


def create_journal_entry(
    voucher_number,
    entry_date,
    period_id,
    entry_type_id,
    narration,
    lines,
    reference_number=None,
    reversal_of_entry_id=None,
    db_path=None,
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

    conn = get_connection(db_path) if db_path else get_connection()
    try:
        with conn:
            period = conn.execute("""
                SELECT p.status AS period_status, f.status AS fiscal_status
                FROM accounting_periods p
                JOIN fiscal_years f ON f.fiscal_year_id=p.fiscal_year_id
                WHERE p.period_id=?
            """, (period_id,)).fetchone()
            if not period or period["period_status"] != "OPEN" or period["fiscal_status"] != "OPEN":
                raise ValueError("Journal period is closed or unavailable.")
            for line in lines:
                account = conn.execute(
                    "SELECT is_active, is_postable FROM accounts WHERE account_id=?",
                    (line["account_id"],),
                ).fetchone()
                if not account or not account["is_active"] or not account["is_postable"]:
                    raise ValueError("Journal contains an inactive or non-postable account.")
                party_id = line.get("party_id")
                if party_id:
                    party = conn.execute(
                        "SELECT is_active FROM parties WHERE party_id=?",
                        (party_id,),
                    ).fetchone()
                    if not party or not party["is_active"]:
                        raise ValueError("Journal contains an inactive party.")
            if not voucher_number or not str(voucher_number).strip():
                entry_type = conn.execute(
                    "SELECT voucher_prefix FROM journal_entry_types WHERE entry_type_id=?",
                    (entry_type_id,),
                ).fetchone()
                if not entry_type:
                    raise ValueError("Entry type does not exist.")
                year = str(entry_date)[:4]
                prefix = f"{entry_type['voucher_prefix']}-{year}-"
                rows = conn.execute(
                    "SELECT voucher_number FROM journal_entries WHERE voucher_number LIKE ?",
                    (prefix + "%",),
                ).fetchall()
                highest = 0
                pattern = re.compile(rf"^{re.escape(prefix)}(\d{{6,}})$")
                for row in rows:
                    match = pattern.match(row["voucher_number"] or "")
                    if match:
                        highest = max(highest, int(match.group(1)))
                voucher_number = f"{prefix}{highest + 1:06d}"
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


def post_journal_entry(entry_id, db_path=None):
    """Post a draft; database triggers perform final validation."""
    conn = get_connection(db_path) if db_path else get_connection()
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


def list_draft_entries(db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        rows = conn.execute("""
            SELECT je.entry_id, je.voucher_number, je.entry_date,
                   je.narration, je.reference_number,
                   COALESCE(SUM(jel.debit_paisa), 0) AS debit_paisa,
                   COALESCE(SUM(jel.credit_paisa), 0) AS credit_paisa
            FROM journal_entries je
            LEFT JOIN journal_entry_lines jel ON jel.entry_id = je.entry_id
            WHERE je.status = 'DRAFT'
            GROUP BY je.entry_id
            ORDER BY je.entry_date DESC, je.entry_id DESC
        """).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_draft_entry(entry_id, db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        header = conn.execute(
            "SELECT * FROM journal_entries WHERE entry_id=? AND status='DRAFT'",
            (entry_id,),
        ).fetchone()
        if not header:
            raise ValueError("Draft entry does not exist.")
        lines = conn.execute("""
            SELECT jel.*, a.account_code, a.account_name,
                   p.party_name
            FROM journal_entry_lines jel
            JOIN accounts a ON a.account_id = jel.account_id
            LEFT JOIN parties p ON p.party_id = jel.party_id
            WHERE jel.entry_id=?
            ORDER BY jel.line_id
        """, (entry_id,)).fetchall()
        return dict(header), [dict(row) for row in lines]
    finally:
        conn.close()


def update_draft_entry(entry_id, entry_date, narration, lines,
                       reference_number=None, voucher_number=None, db_path=None):
    if len(lines) < 2:
        raise ValueError("A journal entry must contain at least two lines.")

    total_debit = sum(int(line.get("debit_paisa", 0)) for line in lines)
    total_credit = sum(int(line.get("credit_paisa", 0)) for line in lines)
    if total_debit <= 0 or total_debit != total_credit:
        raise ValueError("Journal entry must have equal, non-zero debit and credit totals.")

    conn = get_connection(db_path) if db_path else get_connection()
    try:
        with conn:
            header = conn.execute(
                "SELECT status, period_id FROM journal_entries WHERE entry_id=?",
                (entry_id,),
            ).fetchone()
            if not header or header["status"] != "DRAFT":
                raise ValueError("Draft entry does not exist.")
            period = conn.execute("""
                SELECT p.status AS period_status, f.status AS fiscal_status
                FROM accounting_periods p
                JOIN fiscal_years f ON f.fiscal_year_id=p.fiscal_year_id
                WHERE p.period_id=?
            """, (header["period_id"],)).fetchone()
            if not period or period["period_status"] != "OPEN" or period["fiscal_status"] != "OPEN":
                raise ValueError("Journal period is closed or unavailable.")

            conn.execute("""
                UPDATE journal_entries
                SET entry_date=?, narration=?, reference_number=?,
                    voucher_number=COALESCE(?, voucher_number),
                    updated_at=CURRENT_TIMESTAMP
                WHERE entry_id=? AND status='DRAFT'
            """, (entry_date, narration, reference_number, voucher_number, entry_id))
            conn.execute("DELETE FROM journal_entry_lines WHERE entry_id=?", (entry_id,))

            for line in lines:
                debit = int(line.get("debit_paisa", 0))
                credit = int(line.get("credit_paisa", 0))
                if debit < 0 or credit < 0 or (debit > 0) == (credit > 0):
                    raise ValueError("Each line must have either a positive debit or a positive credit.")
                account = conn.execute(
                    "SELECT is_active, is_postable FROM accounts WHERE account_id=?",
                    (line["account_id"],),
                ).fetchone()
                if not account or not account["is_active"] or not account["is_postable"]:
                    raise ValueError("Journal contains an inactive or non-postable account.")
                party_id = line.get("party_id")
                if party_id:
                    party = conn.execute(
                        "SELECT is_active FROM parties WHERE party_id=?",
                        (party_id,),
                    ).fetchone()
                    if not party or not party["is_active"]:
                        raise ValueError("Journal contains an inactive party.")
                conn.execute("""
                    INSERT INTO journal_entry_lines
                    (entry_id, account_id, party_id, description, debit_paisa, credit_paisa)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (entry_id, line["account_id"], line.get("party_id"),
                      line.get("description"), debit, credit))
    finally:
        conn.close()


def delete_draft_entry(entry_id, db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        with conn:
            header = conn.execute(
                "SELECT status FROM journal_entries WHERE entry_id=?",
                (entry_id,),
            ).fetchone()
            if not header or header["status"] != "DRAFT":
                raise ValueError("Draft entry does not exist.")
            conn.execute("DELETE FROM journal_entry_lines WHERE entry_id=?", (entry_id,))
            conn.execute("DELETE FROM journal_entries WHERE entry_id=?", (entry_id,))
    finally:
        conn.close()
