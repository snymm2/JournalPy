import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

import ui.app as app_module


class DraftsUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        app_module.initialize_database()
        app_module.seed_database()
        self.widget = app_module.DraftsWidget()

    def tearDown(self):
        self.widget.close()

    def test_post_success_is_shown_in_page_without_information_dialog(self):
        with (
            patch("ui.app.post_journal_entry"),
            patch.object(app_module.QMessageBox, "information") as information,
        ):
            self.widget.post_id(999)

        information.assert_not_called()
        self.assertEqual(self.widget.status.text(), "Draft posted.")
        self.assertEqual(self.widget.status.property("state"), "success")

    def test_post_error_is_shown_in_page(self):
        with patch(
            "ui.app.post_journal_entry",
            side_effect=ValueError("Cannot post"),
        ):
            self.widget.post_id(999)

        self.assertIn("Cannot post", self.widget.status.text())
        self.assertEqual(self.widget.status.property("state"), "error")


if __name__ == "__main__":
    unittest.main()
