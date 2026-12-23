from database.db import get_connection
from datetime import date


def get_document_aging(as_of_date, db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        rows = conn.execute("""
            SELECT d.document_id, d.document_type, d.document_number,
                   d.document_date, d.due_date, d.original_paisa,
                   p.party_id, p.party_name,
                   COALESCE((
                       SELECT SUM(a.allocated_paisa)
                       FROM accounting_document_allocations a
                       WHERE a.document_id=d.document_id
                   ), 0) AS allocated_paisa
            FROM accounting_documents d
            LEFT JOIN parties p ON p.party_id=d.party_id
            WHERE d.status IN ('OPEN','PART_PAID')
              AND d.document_date <= ?
            ORDER BY d.due_date, d.document_date
        """, (as_of_date,)).fetchall()

        as_of = date.fromisoformat(as_of_date)
        buckets = []
        for row in rows:
            item = dict(row)
            outstanding = item["original_paisa"] - item["allocated_paisa"]
            if outstanding <= 0:
                continue
            due = date.fromisoformat(item["due_date"]) if item["due_date"] else as_of
            days = (as_of - due).days
            if days <= 0:
                bucket = "CURRENT"
            elif days <= 30:
                bucket = "1-30"
            elif days <= 60:
                bucket = "31-60"
            elif days <= 90:
                bucket = "61-90"
            else:
                bucket = "90+"
            item["outstanding_paisa"] = outstanding
            item["age_days"] = max(days, 0)
            item["bucket"] = bucket
            buckets.append(item)
        return buckets
    finally:
        conn.close()
