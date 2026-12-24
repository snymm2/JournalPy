from database.db import get_connection


def resolve_party_control(party_id, role_type=None, db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        party = conn.execute(
            "SELECT * FROM parties WHERE party_id=?",
            (party_id,),
        ).fetchone()
        if not party or not party["is_active"]:
            raise ValueError("Party does not exist or is inactive.")

        roles = [
            row["role_type"] for row in conn.execute(
                "SELECT role_type FROM party_roles WHERE party_id=? ORDER BY role_type",
                (party_id,),
            ).fetchall()
        ]
        if not roles:
            raise ValueError("Party has no role; configure CUSTOMER or SUPPLIER.")

        if role_type:
            if role_type not in roles:
                raise ValueError("Party does not have the selected role.")
            candidates = [role_type]
        elif len(roles) == 1:
            candidates = roles
        else:
            raise ValueError(
                "Party has multiple roles; choose CUSTOMER or SUPPLIER."
            )

        role = candidates[0]
        override = conn.execute("""
            SELECT account_id FROM party_control_overrides
            WHERE party_id=? AND role_type=?
        """, (party_id, role)).fetchone()
        if override:
            account_id = override["account_id"]
        else:
            mapping = conn.execute("""
                SELECT account_id FROM party_control_mappings
                WHERE role_type=? AND is_active=1
            """, (role,)).fetchone()
            if not mapping:
                raise ValueError(f"No control account mapping configured for {role}.")
            account_id = mapping["account_id"]

        account = conn.execute("""
            SELECT account_id, account_code, account_name, is_active, is_postable
            FROM accounts WHERE account_id=?
        """, (account_id,)).fetchone()
        if not account or not account["is_active"] or not account["is_postable"]:
            raise ValueError("Resolved control account is inactive or not postable.")

        return {
            "kind": "party",
            "party_id": party_id,
            "party_name": party["party_name"],
            "role_type": role,
            "account_id": account["account_id"],
            "account_code": account["account_code"],
            "account_name": account["account_name"],
        }
    finally:
        conn.close()


def search_particulars(query="", db_path=None):
    conn = get_connection(db_path) if db_path else get_connection()
    try:
        search = f"%{query.strip()}%"
        accounts = conn.execute("""
            SELECT account_id, account_code, account_name
            FROM accounts
            WHERE is_active=1 AND is_postable=1
              AND (account_name LIKE ? OR account_code LIKE ?)
            ORDER BY account_name
        """, (search, search)).fetchall()

        parties = conn.execute("""
            SELECT p.party_id, p.party_code, p.party_name,
                   GROUP_CONCAT(pr.role_type, ', ') AS roles
            FROM parties p
            LEFT JOIN party_roles pr ON pr.party_id=p.party_id
            WHERE p.is_active=1
              AND (p.party_name LIKE ? OR COALESCE(p.party_code, '') LIKE ?)
            GROUP BY p.party_id
            ORDER BY p.party_name
        """, (search, search)).fetchall()

        results = [{
            "kind": "account",
            "id": row["account_id"],
            "label": f"{row['account_name']} ({row['account_code']})",
            "account_id": row["account_id"],
            "account_name": row["account_name"],
            "account_code": row["account_code"],
            "party_id": None,
        } for row in accounts]

        for row in parties:
            roles = [role for role in (row["roles"] or "").split(", ") if role]
            if not roles:
                results.append({
                    "kind": "party",
                    "id": row["party_id"],
                    "label": f"{row['party_name']} — no role",
                    "account_id": None,
                    "party_id": row["party_id"],
                    "roles": [],
                })
                continue
            for role in roles:
                try:
                    resolved = resolve_party_control(
                        row["party_id"], role, db_path
                    )
                    label = (
                        f"{row['party_name']} — {resolved['account_name']} "
                        f"[{role}]"
                    )
                except ValueError:
                    label = f"{row['party_name']} — unmapped [{role}]"
                results.append({
                    "kind": "party",
                    "id": f"{row['party_id']}:{role}",
                    "label": label,
                    "account_id": None,
                    "party_id": row["party_id"],
                    "role_type": role,
                    "roles": [role],
                })
        return results
    finally:
        conn.close()
