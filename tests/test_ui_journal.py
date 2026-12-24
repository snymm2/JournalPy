import os
import unittest
import uuid

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QTableWidgetItem

import ui.app as app_module
from database.db import get_connection
from services.journal_service import create_journal_entry, post_journal_entry


class JournalUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        app_module.initialize_database()
        app_module.seed_database()
        self.widget = app_module.JournalWidget()

    def tearDown(self):
        self.widget.close()

    def test_rupees_to_paisa_and_paisa_to_rupees(self):
        self.assertEqual(app_module.rupees_to_paisa("125.50"), 12550)
        self.assertEqual(app_module.paisa_to_rupees(12550), "125.50")
        with self.assertRaises(ValueError):
            app_module.rupees_to_paisa("-1")

    def test_add_remove_and_minimum_two_lines(self):
        self.assertEqual(self.widget.line_count, 2)
        self.widget.add_line()
        self.assertEqual(self.widget.line_count, 3)

        self.widget.remove_line(2)
        self.assertEqual(self.widget.line_count, 2)

    def test_clear_resets_header_and_two_lines(self):
        self.widget.voucher.setText("TEST-1")
        self.widget.narration.setText("Test")
        self.widget.add_line()
        self.widget.lines.setItem(0, 1, QTableWidgetItem("Description"))
        self.widget.lines.setItem(0, 2, QTableWidgetItem("Rs. 10.00"))

        self.widget.clear()

        self.assertEqual(self.widget.line_count, 2)
        self.assertEqual(self.widget.voucher.text(), "")
        self.assertEqual(self.widget.narration.text(), "")
        for row in range(2):
            description = self.widget.lines.item(row, 1)
            debit = self.widget.lines.item(row, 2)
            credit = self.widget.lines.item(row, 3)
            self.assertFalse(description and description.text())
            self.assertFalse(debit and debit.text())
            self.assertFalse(credit and credit.text())
        self.assertEqual(self.widget.lines.rowCount(), 2)
        self.assertEqual(self.widget.lines.columnSpan(0, 0), 1)

    def test_journal_register_has_search_control_and_filters(self):
        register = app_module.JournalRegisterWidget()
        try:
            self.assertIsNotNone(register.search)
            register.search.setText("nothing-can-match-this")
            register.refresh()
            self.assertEqual(register.table.rowCount(), 0)
        finally:
            register.close()

    def test_direct_control_account_collects_without_party(self):
        containers = []
        for row in range(2):
            container = self.widget.lines.cellWidget(row, 0)
            particular = container.findChild(app_module.SearchCombo, "particular")
            containers.append(particular)
        account_index = containers[0].findText("Accounts Receivable")
        if account_index < 0:
            account_index = next(
                (i for i in range(containers[0].count())
                 if "Accounts Receivable" in containers[0].itemText(i)),
                -1,
            )
        self.assertGreaterEqual(account_index, 0)
        containers[0].setCurrentIndex(account_index)
        cash_index = next(
            i for i in range(containers[1].count())
            if "Cash" in containers[1].itemText(i)
        )
        containers[1].setCurrentIndex(cash_index)
        self.widget.lines.setItem(0, 2, QTableWidgetItem("Rs. 100.00"))
        self.widget.lines.setItem(1, 3, QTableWidgetItem("Rs. 100.00"))
        lines = self.widget.collect_lines()
        receivable = next(line for line in lines if line["debit_paisa"] == 10000)
        self.assertIsNone(receivable["party_id"])

    def test_control_account_exact_selection_does_not_retain_party_data(self):
        conn = get_connection()
        with conn:
            cursor = conn.execute("""
                INSERT INTO parties (party_code, party_name, party_type)
                VALUES (?, 'UI AR Party', 'ORGANIZATION')
            """, (f"UI-AR-{uuid.uuid4().hex}",))
            party_id = cursor.lastrowid
            conn.execute(
                "INSERT INTO party_roles (party_id, role_type) VALUES (?, 'CUSTOMER')",
                (party_id,),
            )
        conn.close()
        self.widget.refresh_selectors()
        container = self.widget.lines.cellWidget(0, 0)
        particular = container.findChild(app_module.SearchCombo, "particular")
        party_index = next(
            i for i in range(particular.count())
            if particular.itemData(i)
            and particular.itemData(i).get("kind") == "party"
            and "Accounts Receivable" in particular.itemText(i)
        )
        account_index = next(
            i for i in range(particular.count())
            if particular.itemData(i)
            and particular.itemData(i).get("kind") == "account"
            and particular.itemData(i).get("account_name") == "Accounts Receivable"
        )
        particular.setCurrentIndex(party_index)
        particular.setEditText(particular.itemText(account_index))
        selected = particular.selected_particular()
        self.assertEqual(selected["kind"], "account")
        self.assertEqual(selected["account_name"], "Accounts Receivable")

    def test_add_remove_does_not_span_data_rows_and_total_row_persists(self):
        self.widget.add_line()
        self.assertEqual(self.widget.lines.rowCount(), 3)
        self.assertEqual(self.widget.lines.columnSpan(2, 0), 1)
        for row in range(3):
            self.assertEqual(self.widget.lines.columnSpan(row, 0), 1)

        self.widget.remove_line(2)
        self.assertEqual(self.widget.line_count, 2)
        self.assertEqual(self.widget.lines.rowCount(), 2)
        self.assertEqual(self.widget.lines.columnSpan(0, 0), 1)

        self.widget.clear()
        self.assertEqual(self.widget.line_count, 2)
        self.assertEqual(self.widget.lines.rowCount(), 2)
        self.assertEqual(self.widget.lines.columnSpan(0, 0), 1)

    def test_posted_entry_loads_read_only_in_journal_tab(self):
        conn = get_connection()
        period = conn.execute(
            "SELECT period_id FROM accounting_periods WHERE status='OPEN' ORDER BY period_id LIMIT 1"
        ).fetchone()
        entry_type = conn.execute(
            "SELECT entry_type_id FROM journal_entry_types WHERE voucher_prefix='JV'"
        ).fetchone()
        cash = conn.execute(
            "SELECT account_id FROM accounts WHERE account_code='1001'"
        ).fetchone()
        expense = conn.execute(
            "SELECT account_id FROM accounts WHERE account_code='5001'"
        ).fetchone()
        conn.close()
        entry_id = create_journal_entry(
            f"READONLY-{uuid.uuid4().hex}", "2026-12-01", period["period_id"],
            entry_type["entry_type_id"], "Read-only test",
            [
                {"account_id": expense["account_id"], "debit_paisa": 100,
                 "credit_paisa": 0},
                {"account_id": cash["account_id"], "debit_paisa": 0,
                 "credit_paisa": 100},
            ],
        )
        post_journal_entry(entry_id)

        self.widget.load_posted_entry(entry_id)

        self.assertTrue(self.widget.save_draft.isHidden())
        self.assertFalse(self.widget.voucher.isEnabled())
        self.assertFalse(self.widget.read_only_return.isHidden())
        self.widget.exit_read_only()
        self.assertFalse(self.widget.save_draft.isHidden())
        self.assertTrue(self.widget.voucher.isEnabled())
        self.assertEqual(self.widget.voucher.text(), "")
        self.assertEqual(self.widget.narration.text(), "")
        self.assertEqual(self.widget.line_count, 2)
        for row in range(2):
            description = self.widget.lines.item(row, 1)
            debit = self.widget.lines.item(row, 2)
            credit = self.widget.lines.item(row, 3)
            self.assertFalse(description and description.text())
            self.assertFalse(debit and debit.text())
            self.assertFalse(credit and credit.text())

    def test_posted_entry_return_target_is_stored(self):
        conn = get_connection()
        period = conn.execute(
            "SELECT period_id FROM accounting_periods WHERE status='OPEN' ORDER BY period_id LIMIT 1"
        ).fetchone()
        entry_type = conn.execute(
            "SELECT entry_type_id FROM journal_entry_types WHERE voucher_prefix='JV'"
        ).fetchone()
        cash = conn.execute(
            "SELECT account_id FROM accounts WHERE account_code='1001'"
        ).fetchone()
        expense = conn.execute(
            "SELECT account_id FROM accounts WHERE account_code='5001'"
        ).fetchone()
        conn.close()
        entry_id = create_journal_entry(
            f"NAV-{uuid.uuid4().hex}", "2026-12-01", period["period_id"],
            entry_type["entry_type_id"], "Navigation test",
            [
                {"account_id": expense["account_id"], "debit_paisa": 100,
                 "credit_paisa": 0},
                {"account_id": cash["account_id"], "debit_paisa": 0,
                 "credit_paisa": 100},
            ],
        )
        post_journal_entry(entry_id)
        self.widget.load_posted_entry(entry_id, "Ledger")
        self.assertEqual(self.widget.read_only_return_tab, "Ledger")
        self.assertIn("Ledger", self.widget.read_only_return.text())


if __name__ == "__main__":
    unittest.main()
