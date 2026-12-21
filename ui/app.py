import sys

from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtWidgets import QCompleter
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPushButton, QCheckBox, QTabWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QListWidget,
    QListWidgetItem, QStackedWidget,
)

from database.db import initialize_database, get_connection
from database.seed import seed_database
from reports.exports import export_csv, export_json, export_xlsx
from reports.ledger import get_account_ledger
from reports.trial_balance import get_trial_balance
from services.account_service import create_account, list_accounts, update_account
from services.journal_service import (
    create_journal_entry, delete_draft_entry, get_draft_entry,
    list_draft_entries, post_journal_entry, update_draft_entry,
)
from services.party_service import create_party, get_party_transactions, list_parties


class DataChanges(QObject):
    accounts_changed = Signal()
    parties_changed = Signal()
    drafts_changed = Signal()


CHANGES = DataChanges()


def fill_table(table, rows, columns):
    table.setColumnCount(len(columns))
    table.setHorizontalHeaderLabels([label for label, _ in columns])
    table.setRowCount(len(rows))
    for row_index, row in enumerate(rows):
        for column_index, (_, key) in enumerate(columns):
            value = row.get(key, "")
            table.setItem(row_index, column_index, QTableWidgetItem("" if value is None else str(value)))


class SearchCombo(QComboBox):
    def __init__(self, include_none=False):
        super().__init__()
        self.setEditable(True)
        if include_none:
            self.addItem("", None)
        completer = self.completer()
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)


class AccountsWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.account_id = None
        self.code = QLineEdit()
        self.name = QLineEdit()
        self.account_type = QComboBox()
        self.account_type.addItems(["ASSET", "LIABILITY", "EQUITY", "INCOME", "EXPENSE"])
        self.parent = QComboBox()
        self.description = QLineEdit()
        self.active = QCheckBox("Active")
        self.active.setChecked(True)
        self.postable = QCheckBox("Postable")
        self.postable.setChecked(True)
        form.addRow("Code", self.code)
        form.addRow("Name", self.name)
        form.addRow("Type", self.account_type)
        form.addRow("Parent", self.parent)
        form.addRow("Description", self.description)
        form.addRow(self.active)
        form.addRow(self.postable)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        save = QPushButton("Save")
        save.clicked.connect(self.save)
        clear = QPushButton("Clear")
        clear.clicked.connect(self.clear_form)
        buttons.addWidget(save)
        buttons.addWidget(clear)
        layout.addLayout(buttons)

        self.table = QTableWidget()
        self.table.itemSelectionChanged.connect(self.load_selected)
        layout.addWidget(self.table)
        self.refresh()

    def refresh(self):
        rows = list_accounts()
        fill_table(self.table, rows, [
            ("ID", "account_id"), ("Code", "account_code"), ("Name", "account_name"),
            ("Type", "account_type"), ("Parent", "parent_name"), ("Active", "is_active"),
            ("Postable", "is_postable"),
        ])
        current = self.parent.currentData() if self.parent.count() else None
        self.parent.clear()
        self.parent.addItem("(No parent)", None)
        for row in rows:
            self.parent.addItem(f"{row['account_code']} - {row['account_name']}", row["account_id"])
        index = self.parent.findData(current)
        if index >= 0:
            self.parent.setCurrentIndex(index)
        CHANGES.accounts_changed.emit()

    def clear_form(self):
        self.account_id = None
        self.code.clear()
        self.name.clear()
        self.description.clear()
        self.active.setChecked(True)
        self.postable.setChecked(True)

    def load_selected(self):
        items = self.table.selectedItems()
        if not items:
            return
        row = items[0].row()
        accounts = list_accounts()
        if row >= len(accounts):
            return
        account = accounts[row]
        self.account_id = account["account_id"]
        self.code.setText(account["account_code"] or "")
        self.name.setText(account["account_name"] or "")
        self.account_type.setCurrentText(account["account_type"])
        self.description.setText(account["description"] or "")
        self.active.setChecked(bool(account["is_active"]))
        self.postable.setChecked(bool(account["is_postable"]))
        index = self.parent.findData(account["parent_account_id"])
        self.parent.setCurrentIndex(index if index >= 0 else 0)

    def save(self):
        try:
            values = (
                self.code.text().strip(), self.name.text().strip(),
                self.account_type.currentText(), self.parent.currentData(),
                self.description.text().strip() or None,
                int(self.active.isChecked()), int(self.postable.isChecked()),
            )
            if not values[0] or not values[1]:
                raise ValueError("Account code and name are required.")
            if self.account_id:
                update_account(self.account_id, *values)
            else:
                create_account(*values)
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))
            return
        self.clear_form()
        self.refresh()


class PartiesWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit()
        self.code = QLineEdit()
        self.party_type = QComboBox()
        self.party_type.addItems(["ORGANIZATION", "INDIVIDUAL"])
        self.role = QComboBox()
        self.role.addItems(["CUSTOMER", "SUPPLIER", "EMPLOYEE", "OTHER"])
        form.addRow("Name", self.name)
        form.addRow("Code", self.code)
        form.addRow("Party type", self.party_type)
        form.addRow("Role", self.role)
        layout.addLayout(form)
        add_button = QPushButton("Add party")
        add_button.clicked.connect(self.add_party)
        layout.addWidget(add_button)
        self.table = QTableWidget()
        layout.addWidget(self.table)
        self.refresh()

    def add_party(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, "Validation", "Party name is required.")
            return
        try:
            create_party(
                self.name.text().strip(), self.party_type.currentText(),
                self.code.text().strip() or None, roles=[self.role.currentText()],
            )
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))
            return
        self.name.clear()
        self.code.clear()
        self.refresh()
        CHANGES.parties_changed.emit()

    def refresh(self):
        fill_table(self.table, list_parties(), [
            ("ID", "party_id"), ("Code", "party_code"), ("Name", "party_name"),
            ("Type", "party_type"), ("Roles", "roles"),
        ])


class JournalWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.editing_entry_id = None
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.voucher = QLineEdit()
        self.date = QLineEdit()
        self.narration = QLineEdit()
        self.reference = QLineEdit()
        form.addRow("Voucher", self.voucher)
        form.addRow("Date", self.date)
        form.addRow("Narration", self.narration)
        form.addRow("Reference", self.reference)
        layout.addLayout(form)

        self.lines = QTableWidget(4, 4)
        self.lines.setHorizontalHeaderLabels(["Particulars", "Description", "Debit paisa", "Credit paisa"])
        layout.addWidget(self.lines)
        for row in range(4):
            self.lines.setRowHeight(row, 58)

        buttons = QHBoxLayout()
        self.save_draft = QPushButton("Save draft")
        self.save_draft.clicked.connect(self.save)
        clear = QPushButton("Clear")
        clear.clicked.connect(self.clear)
        buttons.addWidget(self.save_draft)
        buttons.addWidget(clear)
        layout.addLayout(buttons)

        CHANGES.accounts_changed.connect(self.refresh_selectors)
        CHANGES.parties_changed.connect(self.refresh_selectors)
        CHANGES.drafts_changed.connect(lambda: None)
        self.refresh_selectors()

    def refresh_selectors(self):
        accounts = list_accounts()
        parties = list_parties()
        for row in range(self.lines.rowCount()):
            if self.lines.cellWidget(row, 0):
                container = self.lines.cellWidget(row, 0)
                account = container.findChild(SearchCombo, "account")
                party = container.findChild(SearchCombo, "party")
                party_enabled = container.findChild(QCheckBox, "party_enabled")
            else:
                container = QWidget()
                container_layout = QHBoxLayout(container)
                container_layout.setContentsMargins(2, 2, 2, 2)
                account = SearchCombo()
                account.setObjectName("account")
                party_enabled = QCheckBox("Party")
                party_enabled.setObjectName("party_enabled")
                party = SearchCombo(include_none=True)
                party.setObjectName("party")
                container_layout.addWidget(account)
                container_layout.addWidget(party_enabled)
                container_layout.addWidget(party)
                party_enabled.toggled.connect(party.setVisible)
                party.setVisible(party_enabled.isChecked())
                self.lines.setCellWidget(row, 0, container)

            account_id = account.currentData()
            party_id = party.currentData()
            account.clear()
            for item in accounts:
                if item["is_postable"] and item["is_active"]:
                    account.addItem(f"{item['account_name']} ({item['account_code']})", item["account_id"])
            party.clear()
            party.addItem("", None)
            for item in parties:
                if item["is_active"]:
                    party.addItem(f"{item['party_name']} ({item['party_code'] or '-'})", item["party_id"])
            ai = account.findData(account_id)
            if ai >= 0:
                account.setCurrentIndex(ai)
            party.setVisible(party_enabled.isChecked())
            pi = party.findData(party_id)
            if pi >= 0:
                party.setCurrentIndex(pi)

    def clear(self):
        self.editing_entry_id = None
        self.voucher.clear()
        self.date.clear()
        self.narration.clear()
        self.reference.clear()
        self.voucher.setEnabled(True)
        self.save_draft.setText("Save draft")
        for row in range(self.lines.rowCount()):
            container = self.lines.cellWidget(row, 0)
            if container:
                container.findChild(SearchCombo, "account").setCurrentIndex(-1)
                container.findChild(SearchCombo, "party").setCurrentIndex(0)
                container.findChild(QCheckBox, "party_enabled").setChecked(False)
            for col in (1, 2, 3):
                self.lines.setItem(row, col, QTableWidgetItem(""))

    def collect_lines(self):
        lines = []
        for row in range(self.lines.rowCount()):
            container = self.lines.cellWidget(row, 0)
            if not container:
                continue
            account = container.findChild(SearchCombo, "account")
            party = container.findChild(SearchCombo, "party")
            party_enabled = container.findChild(QCheckBox, "party_enabled")
            account_id = account.currentData()
            if account_id is None:
                continue
            def text(col):
                item = self.lines.item(row, col)
                return item.text().strip() if item else ""
            lines.append({
                "account_id": account_id,
                "party_id": party.currentData() if party_enabled.isChecked() else None,
                "description": text(1) or None,
                "debit_paisa": int(text(2) or 0),
                "credit_paisa": int(text(3) or 0),
            })
        return lines

    def save(self):
        try:
            lines = self.collect_lines()
            if self.editing_entry_id:
                update_draft_entry(
                    self.editing_entry_id, self.date.text().strip(),
                    self.narration.text().strip(), lines,
                    self.reference.text().strip() or None,
                )
            else:
                with get_connection() as conn:
                    period = conn.execute(
                        "SELECT period_id FROM accounting_periods WHERE status='OPEN' ORDER BY period_id DESC LIMIT 1"
                    ).fetchone()
                    entry_type = conn.execute(
                        "SELECT entry_type_id FROM journal_entry_types WHERE type_name='Journal Voucher'"
                    ).fetchone()
                if not period or not entry_type:
                    raise ValueError("An open period and Journal Voucher type are required.")
                create_journal_entry(
                    self.voucher.text().strip(), self.date.text().strip(),
                    period["period_id"], entry_type["entry_type_id"],
                    self.narration.text().strip(), lines,
                    self.reference.text().strip() or None,
                )
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))
            return
        CHANGES.drafts_changed.emit()
        QMessageBox.information(self, "Journal", "Draft saved.")

    def load_draft(self, entry_id):
        try:
            header, lines = get_draft_entry(entry_id)
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))
            return
        self.editing_entry_id = entry_id
        self.voucher.setText(header["voucher_number"])
        self.voucher.setEnabled(False)
        self.date.setText(header["entry_date"])
        self.narration.setText(header["narration"] or "")
        self.reference.setText(header["reference_number"] or "")
        self.save_draft.setText("Update draft")
        self.refresh_selectors()
        for row in range(self.lines.rowCount()):
            container = self.lines.cellWidget(row, 0)
            account = container.findChild(SearchCombo, "account")
            party = container.findChild(SearchCombo, "party")
            party_enabled = container.findChild(QCheckBox, "party_enabled")
            account.setCurrentIndex(-1)
            party.setCurrentIndex(0)
            party_enabled.setChecked(False)
            for col in (1, 2, 3):
                self.lines.setItem(row, col, QTableWidgetItem(""))
        for row, line in enumerate(lines[:self.lines.rowCount()]):
            container = self.lines.cellWidget(row, 0)
            account = container.findChild(SearchCombo, "account")
            party = container.findChild(SearchCombo, "party")
            party_enabled = container.findChild(QCheckBox, "party_enabled")
            ai = account.findData(line["account_id"])
            pi = party.findData(line["party_id"])
            account.setCurrentIndex(ai)
            party_enabled.setChecked(line["party_id"] is not None)
            party.setCurrentIndex(pi if pi >= 0 else 0)
            self.lines.setItem(row, 1, QTableWidgetItem(line["description"] or ""))
            self.lines.setItem(row, 2, QTableWidgetItem(str(line["debit_paisa"] or "")))
            self.lines.setItem(row, 3, QTableWidgetItem(str(line["credit_paisa"] or "")))


class PartyHistoryWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.party = QComboBox()
        refresh = QPushButton("Show transactions")
        refresh.clicked.connect(self.refresh)
        controls.addWidget(QLabel("Party"))
        controls.addWidget(self.party)
        controls.addWidget(refresh)
        layout.addLayout(controls)
        self.table = QTableWidget()
        layout.addWidget(self.table)
        CHANGES.parties_changed.connect(self.load_parties)
        self.load_parties()

    def load_parties(self):
        current = self.party.currentData()
        self.party.clear()
        for party in list_parties():
            self.party.addItem(party["party_name"], party["party_id"])
        index = self.party.findData(current)
        if index >= 0:
            self.party.setCurrentIndex(index)

    def refresh(self):
        if self.party.count() == 0:
            return
        rows = get_party_transactions(self.party.currentData())
        for row in rows:
            row["debit"] = row["debit_paisa"] / 100
            row["credit"] = row["credit_paisa"] / 100
            row["running"] = row["running_paisa"] / 100
        fill_table(self.table, rows, [
            ("Date", "entry_date"), ("Voucher", "voucher_number"), ("Account", "account_name"),
            ("Debit", "debit"), ("Credit", "credit"), ("Running", "running"),
        ])


class DraftsWidget(QWidget):
    edit_requested = None

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        self.table = QTableWidget()
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.table)
        buttons = QHBoxLayout()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        edit = QPushButton("Edit")
        edit.clicked.connect(self.edit)
        post = QPushButton("Post")
        post.clicked.connect(self.post)
        delete = QPushButton("Delete")
        delete.clicked.connect(self.delete)
        buttons.addWidget(refresh)
        buttons.addWidget(edit)
        buttons.addWidget(post)
        buttons.addWidget(delete)
        layout.addLayout(buttons)
        CHANGES.drafts_changed.connect(self.refresh)
        self.refresh()

    def selected_id(self):
        items = self.table.selectedItems()
        if not items:
            return None
        row = items[0].row()
        id_item = self.table.item(row, 0)
        return int(id_item.text()) if id_item else None

    def refresh(self):
        fill_table(self.table, list_draft_entries(), [
            ("ID", "entry_id"), ("Voucher", "voucher_number"), ("Date", "entry_date"),
            ("Narration", "narration"), ("Debit paisa", "debit_paisa"),
            ("Credit paisa", "credit_paisa"),
        ])

    def edit(self):
        entry_id = self.selected_id()
        if entry_id and self.edit_requested:
            self.edit_requested(entry_id)

    def post(self):
        entry_id = self.selected_id()
        if not entry_id:
            return
        try:
            post_journal_entry(entry_id)
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))
            return
        CHANGES.drafts_changed.emit()
        QMessageBox.information(self, "Journal", "Draft posted.")

    def delete(self):
        entry_id = self.selected_id()
        if not entry_id:
            return
        if QMessageBox.question(self, "Delete draft", "Delete this draft entry?") != QMessageBox.Yes:
            return
        try:
            delete_draft_entry(entry_id)
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))
            return
        CHANGES.drafts_changed.emit()


class LedgerWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.account = SearchCombo()
        self.start_date = QLineEdit()
        self.end_date = QLineEdit()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        controls.addWidget(QLabel("Account"))
        controls.addWidget(self.account)
        controls.addWidget(QLabel("From"))
        controls.addWidget(self.start_date)
        controls.addWidget(QLabel("To"))
        controls.addWidget(self.end_date)
        controls.addWidget(refresh)
        layout.addLayout(controls)
        self.table = QTableWidget()
        layout.addWidget(self.table)
        CHANGES.accounts_changed.connect(self.load_accounts)
        self.load_accounts()

    def load_accounts(self):
        current = self.account.currentData()
        self.account.clear()
        for account in list_accounts():
            if account["is_postable"] and account["is_active"]:
                self.account.addItem(
                    f"{account['account_name']} ({account['account_code']})",
                    account["account_id"],
                )
        index = self.account.findData(current)
        if index >= 0:
            self.account.setCurrentIndex(index)

    def refresh(self):
        account_id = self.account.currentData()
        if account_id is None:
            QMessageBox.warning(self, "Ledger", "Select an account.")
            return
        rows = get_account_ledger(
            account_id,
            self.start_date.text().strip() or None,
            self.end_date.text().strip() or None,
        )
        for row in rows:
            row["debit"] = row["debit_paisa"] / 100
            row["credit"] = row["credit_paisa"] / 100
            row["running"] = row["running_paisa"] / 100
        fill_table(self.table, rows, [
            ("Date", "entry_date"), ("Voucher", "voucher_number"),
            ("Narration", "narration"), ("Party", "party_name"),
            ("Description", "description"), ("Debit", "debit"),
            ("Credit", "credit"), ("Running", "running"),
        ])


class TrialBalanceWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.as_of = QLineEdit("2026-12-31")
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        export_button = QPushButton("Export")
        export_button.clicked.connect(self.export)
        controls.addWidget(QLabel("As of"))
        controls.addWidget(self.as_of)
        controls.addWidget(refresh)
        controls.addWidget(export_button)
        layout.addLayout(controls)
        self.table = QTableWidget()
        layout.addWidget(self.table)
        self.rows = []

    def refresh(self):
        try:
            self.rows = get_trial_balance(self.as_of.text().strip())
            fill_table(self.table, self.rows, [
                ("Code", "account_code"), ("Account", "account_name"), ("Type", "account_type"),
                ("Debit paisa", "total_debit"), ("Credit paisa", "total_credit"),
                ("Net", "net_balance"),
            ])
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))

    def export(self):
        if not self.rows:
            self.refresh()
        destination, selected_filter = QFileDialog.getSaveFileName(
            self, "Export trial balance", "", "CSV (*.csv);;JSON (*.json);;Excel (*.xlsx)"
        )
        if not destination:
            return
        if destination.lower().endswith(".xlsx") or "Excel" in selected_filter:
            export_xlsx(self.rows, destination, "Trial Balance")
        elif destination.lower().endswith(".json") or "JSON" in selected_filter:
            export_json(self.rows, destination)
        else:
            export_csv(self.rows, destination)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("JournalPy")
        accounts = AccountsWidget()
        parties = PartiesWidget()
        journal = JournalWidget()
        party_history = PartyHistoryWidget()
        ledger = LedgerWidget()
        drafts = DraftsWidget()
        trial_balance = TrialBalanceWidget()

        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        nav = QListWidget()
        nav.setObjectName("navigation")
        nav.setFixedWidth(190)
        pages = [
            ("Journal", journal),
            ("Draft Entries", drafts),
            ("Accounts", accounts),
            ("Parties", parties),
            ("Ledger", ledger),
            ("Party History", party_history),
            ("Trial Balance", trial_balance),
        ]
        stack = QStackedWidget()
        for name, page in pages:
            QListWidgetItem(name, nav)
            stack.addWidget(page)
        nav.currentRowChanged.connect(stack.setCurrentIndex)
        nav.setCurrentRow(0)

        root_layout.addWidget(nav)
        root_layout.addWidget(stack)
        drafts.edit_requested = lambda entry_id: (
            nav.setCurrentRow(0),
            journal.load_draft(entry_id),
        )
        CHANGES.parties_changed.connect(party_history.load_parties)
        CHANGES.parties_changed.connect(journal.refresh_selectors)
        CHANGES.accounts_changed.connect(journal.refresh_selectors)
        self.setCentralWidget(root)
        self.setStyleSheet("""
            QWidget { background: #f7f8fa; color: #172033; font-size: 13px; }
            QListWidget#navigation { background: #172033; color: #dce5f2; border: none; padding-top: 12px; }
            QListWidget#navigation::item { padding: 11px 14px; border-radius: 6px; margin: 2px 8px; }
            QListWidget#navigation::item:selected { background: #315b9a; color: white; }
            QLineEdit, QComboBox { background: white; border: 1px solid #cbd3df; border-radius: 5px; padding: 5px 7px; min-height: 22px; }
            QTableWidget { background: white; border: 1px solid #dce1e8; gridline-color: #e8ebf0; alternate-background-color: #fafbfc; }
            QHeaderView::section { background: #eef1f5; border: none; border-bottom: 1px solid #d3d9e2; padding: 7px; font-weight: 600; }
            QPushButton { background: white; border: 1px solid #c5cdda; border-radius: 5px; padding: 7px 12px; }
            QPushButton:hover { background: #eef3fb; border-color: #315b9a; }
            QCheckBox { spacing: 6px; }
        """)


def main():
    initialize_database()
    seed_database()
    app = QApplication(sys.argv)
    window = MainWindow()
    window.resize(1050, 700)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
