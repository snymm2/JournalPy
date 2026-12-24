import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import ui.app as app_module


class PartyRoleUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        app_module.initialize_database()
        app_module.seed_database()
        self.widget = app_module.PartiesWidget()

    def tearDown(self):
        self.widget.close()

    def test_party_form_exposes_independent_role_checkboxes(self):
        self.assertIn("CUSTOMER", self.widget.role_checks)
        self.assertIn("SUPPLIER", self.widget.role_checks)
        self.widget.role_checks["CUSTOMER"].setChecked(True)
        self.widget.role_checks["SUPPLIER"].setChecked(True)
        selected = [
            role for role, check in self.widget.role_checks.items()
            if check.isChecked()
        ]
        self.assertEqual(selected, ["CUSTOMER", "SUPPLIER"])


if __name__ == "__main__":
    unittest.main()
