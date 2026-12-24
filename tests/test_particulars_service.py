import tempfile
import unittest
from pathlib import Path

from database.db import get_connection, initialize_database
from services.particulars_service import resolve_party_control, search_particulars


class ParticularsServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.db"
        initialize_database(self.db_path)
        conn = get_connection(self.db_path)
        with conn:
            conn.execute("""
                INSERT INTO accounts (account_code, account_name, account_type)
                VALUES ('2001', 'Sundry Creditors', 'LIABILITY')
            """)
            conn.execute("""
                INSERT INTO accounts (account_code, account_name, account_type)
                VALUES ('1101', 'Sundry Debtors', 'ASSET')
            """)
            conn.execute("""
                INSERT INTO parties (party_code, party_name, party_type)
                VALUES ('SUP-1', 'ABC Supplier', 'ORGANIZATION')
            """)
            party_id = conn.execute(
                "SELECT party_id FROM parties WHERE party_code='SUP-1'"
            ).fetchone()["party_id"]
            creditor_id = conn.execute(
                "SELECT account_id FROM accounts WHERE account_code='2001'"
            ).fetchone()["account_id"]
            conn.execute(
                "INSERT INTO party_roles (party_id, role_type) VALUES (?, 'SUPPLIER')",
                (party_id,),
            )
            conn.execute("""
                INSERT INTO party_control_mappings
                (role_type, account_id) VALUES ('SUPPLIER', ?)
            """, (creditor_id,))
        conn.close()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_supplier_resolves_to_mapped_control_account_and_party(self):
        conn = get_connection(self.db_path)
        party_id = conn.execute(
            "SELECT party_id FROM parties WHERE party_code='SUP-1'"
        ).fetchone()["party_id"]
        conn.close()
        resolved = resolve_party_control(party_id, "SUPPLIER", self.db_path)
        self.assertEqual(resolved["account_code"], "2001")
        self.assertEqual(resolved["party_name"], "ABC Supplier")

    def test_particulars_search_contains_accounts_and_party(self):
        results = search_particulars("", self.db_path)
        kinds = {row["kind"] for row in results}
        self.assertIn("account", kinds)
        self.assertIn("party", kinds)

    def test_party_with_multiple_roles_requires_role_choice(self):
        conn = get_connection(self.db_path)
        party_id = conn.execute(
            "SELECT party_id FROM parties WHERE party_code='SUP-1'"
        ).fetchone()["party_id"]
        debtor_id = conn.execute(
            "SELECT account_id FROM accounts WHERE account_code='1101'"
        ).fetchone()["account_id"]
        with conn:
            conn.execute(
                "INSERT INTO party_roles (party_id, role_type) VALUES (?, 'CUSTOMER')",
                (party_id,),
            )
            conn.execute("""
                INSERT INTO party_control_mappings
                (role_type, account_id) VALUES ('CUSTOMER', ?)
            """, (debtor_id,))
        conn.close()

        with self.assertRaises(ValueError):
            resolve_party_control(party_id, None, self.db_path)

    def test_dual_role_party_search_returns_one_selectable_particular_per_role(self):
        conn = get_connection(self.db_path)
        party_id = conn.execute(
            "SELECT party_id FROM parties WHERE party_code='SUP-1'"
        ).fetchone()["party_id"]
        debtor_id = conn.execute(
            "SELECT account_id FROM accounts WHERE account_code='1101'"
        ).fetchone()["account_id"]
        with conn:
            conn.execute(
                "INSERT INTO party_roles (party_id, role_type) VALUES (?, 'CUSTOMER')",
                (party_id,),
            )
            conn.execute("""
                INSERT INTO party_control_mappings
                (role_type, account_id) VALUES ('CUSTOMER', ?)
            """, (debtor_id,))
        conn.close()

        role_results = [
            row for row in search_particulars("ABC", self.db_path)
            if row["kind"] == "party"
            and row["party_id"] == party_id
        ]
        self.assertEqual(
            {row["role_type"] for row in role_results},
            {"CUSTOMER", "SUPPLIER"},
        )
        self.assertEqual(len(role_results), 2)


if __name__ == "__main__":
    unittest.main()
