import sys
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtWidgets import QCompleter
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPushButton, QCheckBox, QTabWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QListWidget,
    QListWidgetItem,     QStackedWidget, QHeaderView, QScrollArea, QGroupBox,
    QSizePolicy,
)

import qdarktheme

from database.db import initialize_database, get_connection
from database.seed import seed_database
from reports.exports import export_csv, export_json, export_xlsx
from reports.ledger import get_account_ledger
from reports.trial_balance import get_trial_balance
from reports.financial_statements import (
    get_balance_sheet, get_party_subledger_summary, get_profit_and_loss,
)
from reports.aging import get_document_aging
from services.account_service import create_account, list_accounts, update_account
from services.journal_service import (
    create_journal_entry, delete_draft_entry, get_draft_entry,
    list_draft_entries, post_journal_entry, update_draft_entry, next_voucher_number,
)
from services.party_service import (
    create_party, get_party_transactions, list_parties, update_party,
)
from services.particulars_service import resolve_party_control, search_particulars
from services.period_service import close_period, reopen_period
from services.reversal_service import create_reversal_draft


class DataChanges(QObject):
    accounts_changed = Signal()
    parties_changed = Signal()
    drafts_changed = Signal()
    open_party_history = Signal(int, object)
    open_account_ledger = Signal(int, object)
    open_journal_register = Signal()
    open_posted_journal = Signal(int, str)
    open_page = Signal(str)
    draft_updated = Signal()


CHANGES = DataChanges()


def fill_table(table, rows, columns):
    table.setColumnCount(len(columns))
    table.setHorizontalHeaderLabels([label for label, _ in columns])
    table.setRowCount(len(rows))
    table.verticalHeader().setDefaultSectionSize(30)
    table.horizontalHeader().setMinimumSectionSize(90)
    for row_index, row in enumerate(rows):
        for column_index, (_, key) in enumerate(columns):
            value = row.get(key, "")
            table.setItem(row_index, column_index, QTableWidgetItem("" if value is None else str(value)))


def configure_link_column(table, column, width):
    header = table.horizontalHeader()
    header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
    table.setColumnWidth(column, width)
    table.horizontalHeader().setMinimumSectionSize(64)
    table.horizontalHeader().setSectionsMovable(True)


def rupees_to_paisa(text):
    cleaned = (text or "").strip().replace("Rs.", "").replace("Rs", "").replace(",", "")
    if not cleaned:
        return 0
    try:
        rupees = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError("Enter a valid number in rupees.") from exc
    if rupees < 0:
        raise ValueError("Amounts cannot be negative.")
    paisa = rupees * 100
    if paisa != paisa.to_integral_value():
        raise ValueError("Maximum precision is one paisa.")
    return int(paisa)


def paisa_to_rupees(paisa):
    if paisa is None or paisa == "":
        return ""
    if int(paisa) == 0:
        return "0.00"
    return f"{Decimal(int(paisa)) / 100:.2f}"


def right_center_alignment():
    # Python 3.14/PySide enum combinations can recurse; horizontal right alignment
    # is sufficient for amount cells in the table.
    return Qt.AlignmentFlag.AlignRight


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
        self.textActivated.connect(self._sync_activated_text)

    def _sync_activated_text(self, text):
        index = self.findText(text, Qt.MatchExactly)
        if index >= 0:
            self.setCurrentIndex(index)

    def selected_particular(self):
        text = self.currentText().strip()
        if not text:
            return None
        index = self.findText(text, Qt.MatchExactly)
        if index >= 0:
            self.setCurrentIndex(index)
            return self.itemData(index)
        selected_index = self.currentIndex()
        if 0 <= selected_index < self.count():
            selected = self.itemData(selected_index)
            if selected and self.itemText(selected_index).strip() == text:
                return selected
        return None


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
        self.save_button = QPushButton("Add account")
        self.save_button.clicked.connect(self.save)
        clear = QPushButton("Clear")
        clear.clicked.connect(self.clear_form)
        buttons.addWidget(self.save_button)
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
        self.save_button.setText("Add account")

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
        self.save_button.setText("Update account")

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
        self.party_id = None
        self.name = QLineEdit()
        self.code = QLineEdit()
        self.party_type = QComboBox()
        self.party_type.addItems(["ORGANIZATION", "INDIVIDUAL"])
        self.role_checks = {
            role: QCheckBox(role.title())
            for role in ("CUSTOMER", "SUPPLIER", "EMPLOYEE", "OTHER")
        }
        roles_widget = QWidget()
        roles_layout = QHBoxLayout(roles_widget)
        roles_layout.setContentsMargins(0, 0, 0, 0)
        for check in self.role_checks.values():
            roles_layout.addWidget(check)
        self.phone = QLineEdit()
        self.email = QLineEdit()
        self.address = QLineEdit()
        self.active = QCheckBox("Active")
        self.active.setChecked(True)
        form.addRow("Name", self.name)
        form.addRow("Code", self.code)
        form.addRow("Party type", self.party_type)
        form.addRow("Roles", roles_widget)
        form.addRow("Phone", self.phone)
        form.addRow("Email", self.email)
        form.addRow("Address", self.address)
        form.addRow(self.active)
        layout.addLayout(form)
        buttons = QHBoxLayout()
        self.save_button = QPushButton("Add party")
        self.save_button.clicked.connect(self.save_party)
        clear = QPushButton("Clear")
        clear.clicked.connect(self.clear_form)
        buttons.addWidget(self.save_button)
        buttons.addWidget(clear)
        layout.addLayout(buttons)
        self.table = QTableWidget()
        self.table.itemSelectionChanged.connect(self.load_selected)
        layout.addWidget(self.table)
        self.refresh()

    def clear_form(self):
        self.party_id = None
        self.name.clear()
        self.code.clear()
        self.phone.clear()
        self.email.clear()
        self.address.clear()
        self.active.setChecked(True)
        for check in self.role_checks.values():
            check.setChecked(False)
        self.save_button.setText("Add party")

    def load_selected(self):
        items = self.table.selectedItems()
        if not items:
            return
        row = items[0].row()
        parties = list_parties()
        if row >= len(parties):
            return
        party = parties[row]
        self.party_id = party["party_id"]
        self.name.setText(party["party_name"] or "")
        self.code.setText(party["party_code"] or "")
        self.party_type.setCurrentText(party["party_type"])
        self.phone.setText(party["phone"] or "")
        self.email.setText(party["email"] or "")
        self.address.setText(party["address"] or "")
        self.active.setChecked(bool(party["is_active"]))
        roles = [role for role in (party["roles"] or "").split(", ") if role]
        for role, check in self.role_checks.items():
            check.setChecked(role in roles)
        self.save_button.setText("Update party")

    def save_party(self):
        if not self.name.text().strip():
            QMessageBox.warning(self, "Validation", "Party name is required.")
            return
        try:
            roles = [
                role for role, check in self.role_checks.items()
                if check.isChecked()
            ]
            args = (
                self.name.text().strip(), self.party_type.currentText(),
                self.code.text().strip() or None,
                self.phone.text().strip() or None,
                self.email.text().strip() or None,
                self.address.text().strip() or None,
                roles,
            )
            if self.party_id:
                update_party(
                    self.party_id, args[0], args[1], args[2], args[3], args[4],
                    args[5], int(self.active.isChecked()), args[6],
                )
            else:
                create_party(*args)
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))
            return
        self.clear_form()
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
        self.formatting_amount = False
        layout = QVBoxLayout(self)
        self.voucher = QLineEdit()
        suggest_voucher = QPushButton("Suggest")
        suggest_voucher.clicked.connect(self.suggest_voucher)
        voucher_row = QHBoxLayout()
        voucher_row.addWidget(self.voucher)
        voucher_row.addWidget(suggest_voucher)
        self.date = QLineEdit(date.today().isoformat())
        self.date.setPlaceholderText("YYYY-MM-DD")
        self.date.setToolTip("Enter date as YYYY-MM-DD")
        today = QPushButton("Today")
        today.clicked.connect(lambda: self.date.setText(date.today().isoformat()))
        date_row = QHBoxLayout()
        date_row.addWidget(self.date)
        date_row.addWidget(today)
        self.narration = QLineEdit()
        self.reference = QLineEdit()
        form = QFormLayout()
        form.addRow("Voucher", voucher_row)
        form.addRow("Date (YYYY-MM-DD)", date_row)
        form.addRow("Narration", self.narration)
        form.addRow("Reference", self.reference)
        layout.addLayout(form)
        self.validation_message = QLabel("")
        self.validation_message.setWordWrap(True)
        layout.addWidget(self.validation_message)

        self.lines = QTableWidget(3, 5)
        self.lines.setHorizontalHeaderLabels(["Particulars", "Description", "Debit (Rs.)", "Credit (Rs.)", ""])
        self.lines.horizontalHeader().setStretchLastSection(False)
        self.lines.setColumnWidth(0, 360)
        self.lines.setColumnWidth(1, 150)
        self.lines.setColumnWidth(2, 115)
        self.lines.setColumnWidth(3, 115)
        self.lines.setColumnWidth(4, 55)
        journal_header = self.lines.horizontalHeader()
        journal_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        journal_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        journal_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        journal_header.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        journal_header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.lines.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(self.lines)
        self.line_count = 2
        self.line_states = [{}, {}]
        self.lines.itemChanged.connect(self.amount_item_changed)

        footer = QHBoxLayout()
        footer.addWidget(QLabel("TOTAL"))
        footer.addStretch()
        footer.addWidget(QLabel("Debit"))
        self.footer_debit = QLabel("Rs. 0.00")
        self.footer_debit.setMinimumWidth(115)
        footer.addWidget(self.footer_debit)
        footer.addWidget(QLabel("Credit"))
        self.footer_credit = QLabel("Rs. 0.00")
        self.footer_credit.setMinimumWidth(115)
        footer.addWidget(self.footer_credit)
        layout.addLayout(footer)

        self.add_row = QPushButton("Add line")
        self.add_row.clicked.connect(self.add_line)
        layout.addWidget(self.add_row)

        totals = QHBoxLayout()
        totals.addStretch()
        self.debit_total = QLabel("Debit total: Rs. 0.00")
        self.credit_total = QLabel("Credit total: Rs. 0.00")
        self.balance_status = QLabel("Balanced")
        totals.addWidget(self.debit_total)
        totals.addWidget(self.credit_total)
        totals.addWidget(self.balance_status)
        layout.addLayout(totals)

        buttons = QHBoxLayout()
        self.save_draft = QPushButton("Save draft")
        self.save_draft.clicked.connect(self.save)
        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(self.clear)
        buttons.addWidget(self.save_draft)
        buttons.addWidget(self.clear_button)
        layout.addLayout(buttons)

        CHANGES.accounts_changed.connect(self.refresh_selectors)
        CHANGES.parties_changed.connect(self.refresh_selectors)
        CHANGES.drafts_changed.connect(lambda: None)
        self.sync_line_rows()
        self.refresh_selectors()
        self.update_totals()

    def load_posted_entry(self, entry_id, return_tab="Journal Register"):
        conn = get_connection()
        try:
            header = conn.execute("""
                SELECT je.*, jet.type_name
                FROM journal_entries je
                JOIN journal_entry_types jet ON jet.entry_type_id=je.entry_type_id
                WHERE je.entry_id=? AND je.status='POSTED'
            """, (entry_id,)).fetchone()
            lines = conn.execute("""
                SELECT jel.*, a.account_code, a.account_name, p.party_name
                FROM journal_entry_lines jel
                JOIN accounts a ON a.account_id=jel.account_id
                LEFT JOIN parties p ON p.party_id=jel.party_id
                WHERE jel.entry_id=?
                ORDER BY jel.line_id
            """, (entry_id,)).fetchall()
        finally:
            conn.close()
        if not header:
            raise ValueError("Posted entry not found.")

        self.editing_entry_id = None
        self.read_only_entry_id = entry_id
        self.read_only_return_tab = return_tab
        self.voucher.setText(header["voucher_number"])
        self.date.setText(header["entry_date"])
        self.narration.setText(header["narration"] or "")
        self.reference.setText(header["reference_number"] or "")
        self.save_draft.setVisible(False)
        self.voucher.setEnabled(False)
        self.date.setEnabled(False)
        self.narration.setEnabled(False)
        self.reference.setEnabled(False)
        if not hasattr(self, "read_only_return"):
            self.read_only_return = QPushButton("Return to Journal Register")
            self.read_only_return.clicked.connect(self.return_from_read_only)
            self.layout().addWidget(self.read_only_return)
        self.read_only_return.setText(f"Return to {return_tab}")
        self.read_only_return.setVisible(True)
        self.add_row.setEnabled(False)
        self.clear_button.setEnabled(False)
        for row in range(self.lines.rowCount()):
            remove = self.lines.cellWidget(row, 4)
            if remove:
                remove.setEnabled(False)

        self.line_count = max(2, len(lines))
        self.sync_line_rows()
        self.refresh_selectors()
        for row in range(self.line_count):
            container = self.lines.cellWidget(row, 0)
            particular = container.findChild(SearchCombo, "particular")
            particular.setEnabled(False)
            for col in (1, 2, 3):
                item = self.lines.item(row, col)
                if item:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
        for row, line in enumerate(lines[:self.line_count]):
            container = self.lines.cellWidget(row, 0)
            particular = container.findChild(SearchCombo, "particular")
            particular.setCurrentIndex(-1)
            for index in range(particular.count()):
                item = particular.itemData(index)
                if item and item["kind"] == "party" and item["party_id"] == line["party_id"]:
                    particular.setCurrentIndex(index)
                    break
                if item and item["kind"] == "account" and item["account_id"] == line["account_id"]:
                    particular.setCurrentIndex(index)
                    break
            self.lines.setItem(row, 1, QTableWidgetItem(line["description"] or ""))
            debit = paisa_to_rupees(line["debit_paisa"])
            credit = paisa_to_rupees(line["credit_paisa"])
            self.lines.setItem(row, 2, QTableWidgetItem(f"Rs. {debit}" if debit else ""))
            self.lines.setItem(row, 3, QTableWidgetItem(f"Rs. {credit}" if credit else ""))
        self.validation_message.setText("Posted entry (read-only)")
        self.validation_message.setStyleSheet("color: #475569;")
        self.update_totals()

    def return_to_register(self):
        CHANGES.open_journal_register.emit()

    def exit_read_only(self):
        self.read_only_entry_id = None
        self.save_draft.setVisible(True)
        self.voucher.setEnabled(True)
        self.date.setEnabled(True)
        self.narration.setEnabled(True)
        self.reference.setEnabled(True)
        self.add_row.setEnabled(True)
        self.clear_button.setEnabled(True)
        if hasattr(self, "read_only_return"):
            self.read_only_return.setVisible(False)
        self.refresh_selectors()
        for row in range(self.lines.rowCount()):
            container = self.lines.cellWidget(row, 0)
            if container:
                particular = container.findChild(SearchCombo, "particular")
                if particular:
                    particular.setEnabled(True)
            remove = self.lines.cellWidget(row, 4)
            if remove:
                remove.setEnabled(True)
            for col in (1, 2, 3):
                item = self.lines.item(row, col)
                if item:
                    item.setFlags(item.flags() | Qt.ItemIsEditable)
        self.clear()

    def return_from_read_only(self):
        target = getattr(self, "read_only_return_tab", "Journal Register")
        CHANGES.open_page.emit(target)

    def suggest_voucher(self):
        try:
            with get_connection() as conn:
                entry_type = conn.execute(
                    "SELECT entry_type_id FROM journal_entry_types WHERE type_name='Journal Voucher'"
                ).fetchone()
            if entry_type:
                self.voucher.setText(next_voucher_number(
                    entry_type["entry_type_id"], self.date.text().strip()
                ))
        except Exception as exc:
            self.validation_message.setText(str(exc))
            self.validation_message.setStyleSheet("color: #b42318;")

    def sync_line_rows(self):
        self.lines.clearSpans()
        self.lines.setRowCount(self.line_count)
        for row in range(self.line_count):
            self.lines.setRowHeight(row, 72)

    def capture_line_states(self):
        states = []
        for row in range(self.line_count):
            container = self.lines.cellWidget(row, 0)
            particular = container.findChild(SearchCombo, "particular") if container else None
            selected = particular.selected_particular() if particular else None
            states.append({
                "particular": selected,
                "description": self.lines.item(row, 1).text() if self.lines.item(row, 1) else "",
                "debit": self.lines.item(row, 2).text() if self.lines.item(row, 2) else "",
                "credit": self.lines.item(row, 3).text() if self.lines.item(row, 3) else "",
            })
        return states

    def rebuild_lines(self, states):
        self.line_states = [dict(state) for state in states]
        self.line_count = len(self.line_states)
        self.sync_line_rows()
        self.refresh_selectors()
        for row, state in enumerate(self.line_states):
            container = self.lines.cellWidget(row, 0)
            if container:
                particular = container.findChild(SearchCombo, "particular")
                desired = state.get("particular")
                if desired:
                    for index in range(particular.count()):
                        if particular.itemData(index) == desired:
                            particular.setCurrentIndex(index)
                            break
            self.lines.setItem(row, 1, QTableWidgetItem(state.get("description", "")))
            debit = QTableWidgetItem(state.get("debit", ""))
            credit = QTableWidgetItem(state.get("credit", ""))
            debit.setTextAlignment(right_center_alignment())
            credit.setTextAlignment(right_center_alignment())
            self.lines.setItem(row, 2, debit)
            self.lines.setItem(row, 3, credit)
        self.update_totals()

    def column_span(self, row, column):
        for r in range(self.lines.rowCount()):
            for c in range(self.lines.columnCount()):
                if self.lines.columnSpan(r, c) > 1:
                    if r <= row <= r and c <= column < c + self.lines.columnSpan(r, c):
                        return self.lines.columnSpan(r, c)
        return 1

    def add_line(self):
        states = self.capture_line_states()
        states.append({})
        self.rebuild_lines(states)

    def remove_line(self, row):
        if self.line_count <= 2:
            QMessageBox.information(self, "Journal", "At least two journal lines are required.")
            return
        states = self.capture_line_states()
        states.pop(row)
        self.rebuild_lines(states)

    def amount_item_changed(self, item):
        if self.formatting_amount or item.column() not in (2, 3) or item.row() >= self.line_count:
            return
        text = item.text().strip()
        if not text:
            item.setTextAlignment(right_center_alignment())
            self.update_totals()
            return
        try:
            paisa = rupees_to_paisa(text)
        except ValueError:
            item.setTextAlignment(right_center_alignment())
            self.update_totals()
            return
        self.formatting_amount = True
        item.setText(f"Rs. {paisa_to_rupees(paisa)}")
        item.setTextAlignment(right_center_alignment())
        self.formatting_amount = False
        self.update_totals()

    def update_totals(self):
        if not hasattr(self, "line_count"):
            return
        debit = credit = 0
        for row in range(self.line_count):
            for column, target in ((2, "debit"), (3, "credit")):
                item = self.lines.item(row, column)
                if not item or not item.text():
                    continue
                try:
                    amount = rupees_to_paisa(item.text())
                except ValueError:
                    amount = 0
                if target == "debit":
                    debit += amount
                else:
                    credit += amount
        self.debit_total.setText(f"Debit total: Rs. {paisa_to_rupees(debit)}")
        self.credit_total.setText(f"Credit total: Rs. {paisa_to_rupees(credit)}")
        if debit == credit:
            self.balance_status.setText("Balanced")
        else:
            self.balance_status.setText(f"Unbalanced by Rs. {paisa_to_rupees(abs(debit - credit))}")
        self.footer_debit.setText(f"Rs. {paisa_to_rupees(debit)}")
        self.footer_credit.setText(f"Rs. {paisa_to_rupees(credit)}")

    def refresh_selectors(self):
        for row in range(self.line_count):
            remove = QPushButton("×")
            remove.setToolTip("Remove this line")
            remove.setFixedWidth(36)
            remove.clicked.connect(lambda _checked=False, row=row: self.remove_line(row))
            self.lines.setCellWidget(row, 4, remove)
            if self.lines.cellWidget(row, 0):
                container = self.lines.cellWidget(row, 0)
                particular = container.findChild(SearchCombo, "particular")
            else:
                container = QWidget()
                container_layout = QVBoxLayout(container)
                container_layout.setContentsMargins(2, 2, 2, 2)
                particular = SearchCombo()
                particular.setObjectName("particular")
                particular.setMinimumWidth(340)
                container_layout.addWidget(particular)
                self.lines.setCellWidget(row, 0, container)
            selected = particular.selected_particular()
            particular.clear()
            for item in search_particulars():
                particular.addItem(item["label"], item)
            if selected:
                for index in range(particular.count()):
                    if particular.itemData(index) == selected:
                        particular.setCurrentIndex(index)
                        break

    def clear(self):
        self.editing_entry_id = None
        self.voucher.clear()
        self.date.setText(date.today().isoformat())
        self.narration.clear()
        self.reference.clear()
        self.voucher.setEnabled(True)
        self.save_draft.setText("Save draft")
        self.validation_message.setText("")
        self.rebuild_lines([{}, {}])

    def collect_lines(self):
        lines = []
        for row in range(self.line_count):
            container = self.lines.cellWidget(row, 0)
            if not container:
                continue
            particular = container.findChild(SearchCombo, "particular")
            selected = particular.selected_particular()
            if not selected:
                continue
            if selected["kind"] == "account":
                account_id = selected["account_id"]
                party_id = None
            else:
                roles = selected.get("roles", [])
                role_type = selected.get("role_type")
                if not role_type and len(roles) == 1:
                    role_type = roles[0]
                if not role_type:
                    raise ValueError("Choose a party role for this particular.")
                resolved = resolve_party_control(selected["party_id"], role_type)
                account_id = resolved["account_id"]
                party_id = resolved["party_id"]
            def text(col):
                item = self.lines.item(row, col)
                return item.text().strip() if item else ""
            lines.append({
                "account_id": account_id,
                "party_id": party_id,
                "description": text(1) or None,
                "debit_paisa": rupees_to_paisa(text(2)),
                "credit_paisa": rupees_to_paisa(text(3)),
            })
        return lines

    def save(self):
        try:
            try:
                date.fromisoformat(self.date.text().strip())
            except ValueError as exc:
                raise ValueError("Date must use YYYY-MM-DD format.") from exc
            lines = self.collect_lines()
            if self.editing_entry_id:
                update_draft_entry(
                    self.editing_entry_id, self.date.text().strip(),
                    self.narration.text().strip(), lines,
                    self.reference.text().strip() or None,
                    voucher_number=self.voucher.text().strip() or None,
                )
            else:
                with get_connection() as conn:
                    period = conn.execute(
                        """
                        SELECT period_id FROM accounting_periods
                        WHERE status='OPEN' AND start_date <= ? AND end_date >= ?
                        ORDER BY start_date DESC LIMIT 1
                        """,
                        (self.date.text().strip(), self.date.text().strip()),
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
            self.validation_message.setText(str(exc))
            self.validation_message.setStyleSheet("color: #b42318;")
            return
        self.validation_message.setText("Draft saved.")
        self.validation_message.setStyleSheet("color: #067647;")
        CHANGES.drafts_changed.emit()
        if self.editing_entry_id:
            CHANGES.draft_updated.emit()
        self.clear()

    def load_draft(self, entry_id):
        try:
            header, lines = get_draft_entry(entry_id)
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))
            return
        self.editing_entry_id = entry_id
        self.voucher.setText(header["voucher_number"])
        self.voucher.setEnabled(True)
        self.date.setText(header["entry_date"])
        self.narration.setText(header["narration"] or "")
        self.reference.setText(header["reference_number"] or "")
        self.save_draft.setText("Update draft")
        self.line_count = max(2, len(lines))
        self.sync_line_rows()
        self.refresh_selectors()
        for row in range(self.line_count):
            container = self.lines.cellWidget(row, 0)
            particular = container.findChild(SearchCombo, "particular")
            particular.setCurrentIndex(-1)
            for col in (1, 2, 3):
                self.lines.setItem(row, col, QTableWidgetItem(""))
        for row, line in enumerate(lines[:self.line_count]):
            container = self.lines.cellWidget(row, 0)
            particular = container.findChild(SearchCombo, "particular")
            for index in range(particular.count()):
                item = particular.itemData(index)
                if item and item["kind"] == "party" and item["party_id"] == line["party_id"]:
                    particular.setCurrentIndex(index)
                    break
                if item and item["kind"] == "account" and item["account_id"] == line["account_id"]:
                    particular.setCurrentIndex(index)
                    break
            self.lines.setItem(row, 1, QTableWidgetItem(line["description"] or ""))
            debit = paisa_to_rupees(line["debit_paisa"])
            credit = paisa_to_rupees(line["credit_paisa"])
            debit_item = QTableWidgetItem(f"Rs. {debit}" if debit else "")
            credit_item = QTableWidgetItem(f"Rs. {credit}" if credit else "")
            debit_item.setTextAlignment(right_center_alignment())
            credit_item.setTextAlignment(right_center_alignment())
            self.lines.setItem(row, 2, debit_item)
            self.lines.setItem(row, 3, credit_item)
        self.update_totals()


class PartyHistoryWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.party = QComboBox()
        self.start_date = QLineEdit()
        self.start_date.setPlaceholderText("YYYY-MM-DD")
        self.end_date = QLineEdit()
        self.end_date.setPlaceholderText("YYYY-MM-DD")
        refresh = QPushButton("Show transactions")
        refresh.clicked.connect(self.refresh)
        controls.addWidget(QLabel("Party"))
        controls.addWidget(self.party)
        self.role_filter = QComboBox()
        self.role_filter.addItem("All roles", None)
        self.role_filter.addItem("Customer", "CUSTOMER")
        self.role_filter.addItem("Supplier", "SUPPLIER")
        self.role_filter.currentIndexChanged.connect(self.refresh)
        controls.addWidget(QLabel("Role"))
        controls.addWidget(self.role_filter)
        controls.addWidget(QLabel("From"))
        controls.addWidget(self.start_date)
        controls.addWidget(QLabel("To"))
        controls.addWidget(self.end_date)
        controls.addWidget(refresh)
        layout.addLayout(controls)
        self.table = QTableWidget()
        layout.addWidget(self.table)
        CHANGES.parties_changed.connect(self.load_parties)
        self.load_parties()

    def navigate(self, party_id, context=None):
        context = context or {}
        index = self.party.findData(party_id)
        if index >= 0:
            self.party.setCurrentIndex(index)
        if context.get("start_date"):
            self.start_date.setText(context["start_date"])
        if context.get("end_date"):
            self.end_date.setText(context["end_date"])
        self.navigate_account_id = context.get("account_id")
        self.refresh()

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
        rows = get_party_transactions(
            self.party.currentData(),
            self.start_date.text().strip() or None,
            self.end_date.text().strip() or None,
            getattr(self, "navigate_account_id", None),
            role_type=self.role_filter.currentData(),
        )
        for row in rows:
            row["debit"] = row["debit_paisa"] / 100
            row["credit"] = row["credit_paisa"] / 100
            row["running"] = row["running_paisa"] / 100
        fill_table(self.table, rows, [
            ("Date", "entry_date"), ("Voucher", "voucher_number"), ("Account", "account_name"),
            ("Role", "roles"), ("Debit", "debit"), ("Credit", "credit"), ("Running", "running"),
        ])
        for row_index, item in enumerate(rows):
            if not item.get("account_id"):
                continue
            button = QPushButton(item["account_name"])
            button.setToolTip("Open account ledger")
            button.setMinimumHeight(24)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.clicked.connect(
                lambda _checked=False, account_id=item["account_id"]:
                CHANGES.open_account_ledger.emit(account_id, {})
            )
            self.table.setCellWidget(row_index, 2, button)
        configure_link_column(self.table, 2, 240)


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
        buttons.addWidget(refresh)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.status = QLabel("")
        self.status.setObjectName("statusMessage")
        layout.addWidget(self.status)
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
        rows = list_draft_entries()
        fill_table(self.table, rows, [
            ("ID", "entry_id"), ("Voucher", "voucher_number"), ("Date", "entry_date"),
            ("Narration", "narration"), ("Debit", "debit_paisa"),
            ("Credit", "credit_paisa"),
        ])
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels(["ID", "Voucher", "Date", "Narration", "Debit (Rs.)", "Credit (Rs.)", "Actions"])
        for row, draft in enumerate(rows):
            debit_item = self.table.item(row, 4)
            credit_item = self.table.item(row, 5)
            if debit_item:
                debit_item.setText(f"Rs. {paisa_to_rupees(draft['debit_paisa'])}")
                debit_item.setTextAlignment(right_center_alignment())
            if credit_item:
                credit_item.setText(f"Rs. {paisa_to_rupees(draft['credit_paisa'])}")
                credit_item.setTextAlignment(right_center_alignment())

            actions = QWidget()
            action_layout = QHBoxLayout(actions)
            action_layout.setContentsMargins(2, 2, 2, 2)
            edit = QPushButton("Edit")
            edit.setToolTip("Edit draft")
            edit.clicked.connect(lambda _checked=False, entry_id=draft["entry_id"]: self.edit_id(entry_id))
            post = QPushButton("Post")
            post.setToolTip("Post draft")
            post.clicked.connect(lambda _checked=False, entry_id=draft["entry_id"]: self.post_id(entry_id))
            delete = QPushButton("Delete")
            delete.setToolTip("Delete draft")
            delete.clicked.connect(lambda _checked=False, entry_id=draft["entry_id"]: self.delete_id(entry_id))
            action_layout.addWidget(edit)
            action_layout.addWidget(post)
            action_layout.addWidget(delete)
            self.table.setCellWidget(row, 6, actions)

    def edit_id(self, entry_id):
        if self.edit_requested:
            self.edit_requested(entry_id)

    def post_id(self, entry_id):
        try:
            post_journal_entry(entry_id)
        except Exception as exc:
            self.status.setText(f"Could not post draft: {exc}")
            self.status.setProperty("state", "error")
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)
            return
        CHANGES.drafts_changed.emit()
        self.status.setText("Draft posted.")
        self.status.setProperty("state", "success")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def delete_id(self, entry_id):
        if QMessageBox.question(self, "Delete draft", "Delete this draft entry?") != QMessageBox.Yes:
            return
        try:
            delete_draft_entry(entry_id)
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))
            return
        CHANGES.drafts_changed.emit()


class JournalRegisterWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search voucher, type, reference, or narration")
        self.search.textChanged.connect(self.refresh)
        self.start_date = QLineEdit()
        self.start_date.setPlaceholderText("YYYY-MM-DD")
        self.end_date = QLineEdit()
        self.end_date.setPlaceholderText("YYYY-MM-DD")
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        controls.addWidget(QLabel("Search"))
        controls.addWidget(self.search)
        controls.addWidget(QLabel("From"))
        controls.addWidget(self.start_date)
        controls.addWidget(QLabel("To"))
        controls.addWidget(self.end_date)
        controls.addWidget(refresh)
        layout.addLayout(controls)
        self.table = QTableWidget()
        layout.addWidget(self.table)
        self.refresh()

    def refresh(self):
        clauses = ["je.status='POSTED'"]
        params = []
        if self.start_date.text().strip():
            clauses.append("je.entry_date >= ?")
            params.append(self.start_date.text().strip())
        if self.end_date.text().strip():
            clauses.append("je.entry_date <= ?")
            params.append(self.end_date.text().strip())
        search_text = self.search.text().strip()
        if search_text:
            clauses.append("""(
                je.voucher_number LIKE ? OR jet.type_name LIKE ?
                OR COALESCE(je.reference_number,'') LIKE ?
                OR COALESCE(je.narration,'') LIKE ?
            )""")
            pattern = f"%{search_text}%"
            params.extend([pattern, pattern, pattern, pattern])
        with get_connection() as conn:
            rows = conn.execute(f"""
                SELECT je.entry_id, je.entry_date, je.voucher_number,
                       jet.type_name, je.reference_number, je.narration,
                       COALESCE(SUM(jel.debit_paisa), 0) AS debit_paisa,
                       COALESCE(SUM(jel.credit_paisa), 0) AS credit_paisa
                FROM journal_entries je
                JOIN journal_entry_types jet ON jet.entry_type_id=je.entry_type_id
                LEFT JOIN journal_entry_lines jel ON jel.entry_id=je.entry_id
                WHERE {' AND '.join(clauses)}
                GROUP BY je.entry_id
                ORDER BY je.entry_date, je.entry_id
            """, params).fetchall()
        data = [dict(row) for row in rows]
        fill_table(self.table, data, [
            ("ID", "entry_id"), ("Date", "entry_date"), ("Voucher", "voucher_number"),
            ("Type", "type_name"), ("Reference", "reference_number"), ("Narration", "narration"),
        ])
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "ID", "Date", "Voucher", "Type", "Reference", "Narration", "Actions"
        ])
        for row, entry in enumerate(data):
            actions = QWidget()
            action_layout = QHBoxLayout(actions)
            action_layout.setContentsMargins(2, 2, 2, 2)
            action_layout.setSpacing(4)
            view = QPushButton("👁")
            view.setFixedSize(32, 28)
            view.setToolTip("View entry")
            view.clicked.connect(
                lambda _checked=False, entry_id=entry["entry_id"]: self.view_entry(entry_id)
            )
            reversal = QPushButton("↶")
            reversal.setFixedSize(32, 28)
            reversal.setToolTip("Create reversal draft")
            reversal.clicked.connect(
                lambda _checked=False, entry_id=entry["entry_id"]: self.create_reversal(entry_id)
            )
            action_layout.addWidget(view)
            action_layout.addWidget(reversal)
            self.table.setCellWidget(row, 6, actions)

    def view_entry(self, entry_id):
        CHANGES.open_posted_journal.emit(entry_id, "Journal Register")

    def create_reversal(self, entry_id):
        if QMessageBox.question(
            self, "Reverse journal", "Create a draft reversal for this posted entry?"
        ) != QMessageBox.Yes:
            return
        try:
            reversal_id = create_reversal_draft(entry_id)
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))
            return
        CHANGES.drafts_changed.emit()
        QMessageBox.information(
            self, "Journal", f"Reversal draft #{reversal_id} created."
        )
        self.refresh()


class CashBankWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.account = QComboBox()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        controls.addWidget(QLabel("Cash / Bank account"))
        controls.addWidget(self.account)
        controls.addWidget(refresh)
        layout.addLayout(controls)
        self.table = QTableWidget()
        layout.addWidget(self.table)
        CHANGES.accounts_changed.connect(self.load_accounts)
        self.load_accounts()
        self.refresh()

    def load_accounts(self):
        current = self.account.currentData()
        self.account.clear()
        with get_connection() as conn:
            rows = conn.execute("""
                SELECT account_id, account_code, account_name
                FROM accounts
                WHERE is_active=1 AND is_postable=1
                  AND (account_code LIKE '1001%' OR account_code LIKE '1002%'
                       OR LOWER(account_name) LIKE '%cash%'
                       OR LOWER(account_name) LIKE '%bank%')
                ORDER BY account_code
            """).fetchall()
        for row in rows:
            self.account.addItem(f"{row['account_name']} ({row['account_code']})", row["account_id"])
        index = self.account.findData(current)
        if index >= 0:
            self.account.setCurrentIndex(index)

    def refresh(self):
        account_id = self.account.currentData()
        if not account_id:
            return
        rows = get_account_ledger(account_id)
        for row in rows:
            row["debit"] = row["debit_paisa"] / 100
            row["credit"] = row["credit_paisa"] / 100
            row["running"] = row["running_paisa"] / 100
        fill_table(self.table, rows, [
            ("Date", "entry_date"), ("Voucher", "voucher_number"), ("Narration", "narration"),
            ("Party", "party_name"), ("Debit", "debit"), ("Credit", "credit"), ("Running", "running"),
        ])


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

    def navigate(self, account_id, context=None):
        context = context or {}
        index = self.account.findData(account_id)
        if index >= 0:
            self.account.setCurrentIndex(index)
        self.start_date.setText(context.get("start_date", "") or "")
        self.end_date.setText(context.get("end_date", "") or "")
        self.navigate_party_id = context.get("party_id")
        self.refresh()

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
            ("Account", "counterpart_account_name"), ("Party", "party_name"),
            ("Debit", "debit"),
            ("Credit", "credit"), ("Running", "running"),
        ])
        for row_index, item in enumerate(rows):
            voucher = item["voucher_number"]
            voucher_button = QPushButton(voucher)
            voucher_button.setToolTip("View journal entry")
            voucher_button.clicked.connect(
                lambda _checked=False, entry_id=item["entry_id"]:
                CHANGES.open_posted_journal.emit(entry_id, "Ledger")
            )
            self.table.setCellWidget(row_index, 1, voucher_button)
            if not item.get("party_id"):
                continue
            button = QPushButton(item["party_name"])
            button.setToolTip("Open party history")
            button.setMinimumHeight(24)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.clicked.connect(
                lambda _checked=False, party_id=item["party_id"],
                account_id=self.account.currentData():
                CHANGES.open_party_history.emit(
                    party_id,
                    {
                        "account_id": account_id,
                        "start_date": self.start_date.text().strip() or None,
                        "end_date": self.end_date.text().strip() or None,
                    },
                )
            )
            self.table.setCellWidget(row_index, 3, button)
        configure_link_column(self.table, 1, 150)
        configure_link_column(self.table, 2, 240)
        configure_link_column(self.table, 3, 220)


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
            for row_index, row in enumerate(self.rows):
                button = QPushButton(row["account_name"])
                button.setToolTip("Open account ledger")
                button.setMinimumHeight(24)
                button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                button.clicked.connect(
                    lambda _checked=False, account_id=row["account_id"]:
                    CHANGES.open_account_ledger.emit(account_id, {})
                )
                self.table.setCellWidget(row_index, 1, button)
            configure_link_column(self.table, 1, 240)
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


class FinancialStatementsWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.start_date = QLineEdit()
        self.end_date = QLineEdit()
        self.as_of = QLineEdit(date.today().isoformat())
        report = QComboBox()
        report.addItems(["Profit and Loss", "Balance Sheet", "AR Summary", "AP Summary"])
        refresh = QPushButton("Refresh")
        controls.addWidget(QLabel("From"))
        controls.addWidget(self.start_date)
        controls.addWidget(QLabel("To"))
        controls.addWidget(self.end_date)
        controls.addWidget(QLabel("As of"))
        controls.addWidget(self.as_of)
        controls.addWidget(report)
        controls.addWidget(refresh)
        layout.addLayout(controls)
        self.report = report
        refresh.clicked.connect(self.refresh)
        self.table = QTableWidget()
        layout.addWidget(self.table)
        self.refresh()

    def refresh(self):
        name = self.report.currentText()
        if name == "Profit and Loss":
            rows = get_profit_and_loss(
                self.start_date.text().strip() or None,
                self.end_date.text().strip() or None,
            )
            columns = [
                ("Code", "account_code"), ("Account", "account_name"), ("Type", "account_type"),
                ("Debit", "debit_paisa"), ("Credit", "credit_paisa"),
            ]
        elif name == "Balance Sheet":
            rows = get_balance_sheet(self.as_of.text().strip() or None)
            columns = [
                ("Code", "account_code"), ("Account", "account_name"), ("Type", "account_type"),
                ("Debit", "debit_paisa"), ("Credit", "credit_paisa"),
            ]
        else:
            role = "CUSTOMER" if name == "AR Summary" else "SUPPLIER"
            rows = get_party_subledger_summary(role, self.as_of.text().strip() or None)
            columns = [
                ("Code", "party_code"), ("Party", "party_name"), ("Roles", "roles"),
                ("Debit", "debit_paisa"), ("Credit", "credit_paisa"), ("Net", "net_paisa"),
            ]
        fill_table(self.table, rows, columns)


class AgingWidget(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.as_of = QLineEdit(date.today().isoformat())
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        controls.addWidget(QLabel("As of"))
        controls.addWidget(self.as_of)
        controls.addWidget(refresh)
        layout.addLayout(controls)
        self.table = QTableWidget()
        layout.addWidget(self.table)

    def refresh(self):
        try:
            rows = get_document_aging(self.as_of.text().strip())
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))
            return
        fill_table(self.table, rows, [
            ("Document", "document_number"), ("Type", "document_type"), ("Party", "party_name"),
            ("Due", "due_date"), ("Outstanding", "outstanding_paisa"), ("Age", "age_days"),
            ("Bucket", "bucket"),
        ])


class SettingsWidget(QWidget):
    def __init__(self):
        super().__init__()
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameStyle(0)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        top_layout = QHBoxLayout()
        top_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        organization_group = QGroupBox("Organization")
        organization = QFormLayout(organization_group)
        organization.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.organization_name = QLineEdit()
        self.pan = QLineEdit()
        self.address = QLineEdit()
        self.phone = QLineEdit()
        self.email = QLineEdit()
        for field in (
            self.organization_name, self.pan, self.address, self.phone, self.email
        ):
            field.setMaximumWidth(380)
        organization.addRow("Organization name", self.organization_name)
        organization.addRow("PAN", self.pan)
        organization.addRow("Address", self.address)
        organization.addRow("Phone", self.phone)
        organization.addRow("Email", self.email)

        org_save = QPushButton("Save organization")
        org_save.clicked.connect(self.save_organization)
        organization.addRow("", org_save)

        fiscal_group = QGroupBox("Fiscal year")
        fiscal = QFormLayout(fiscal_group)
        fiscal.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.fiscal_name = QLineEdit()
        self.fiscal_start = QLineEdit()
        self.fiscal_end = QLineEdit()
        for field in (self.fiscal_name, self.fiscal_start, self.fiscal_end):
            field.setMaximumWidth(380)
        fiscal.addRow("Fiscal year name", self.fiscal_name)
        fiscal.addRow("Start (YYYY-MM-DD)", self.fiscal_start)
        fiscal.addRow("End (YYYY-MM-DD)", self.fiscal_end)
        fiscal_save = QPushButton("Add fiscal year")
        fiscal_save.clicked.connect(self.save_fiscal_year)
        fiscal.addRow("", fiscal_save)

        top_layout.addWidget(organization_group, 1)
        top_layout.addWidget(fiscal_group, 1)
        layout.addLayout(top_layout)

        periods_group = QGroupBox("Accounting period")
        periods = QFormLayout(periods_group)
        periods.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.period_fiscal_year = QComboBox()
        self.period_name = QLineEdit()
        self.period_start = QLineEdit()
        self.period_end = QLineEdit()
        self.period_fiscal_year.setMaximumWidth(380)
        for field in (self.period_name, self.period_start, self.period_end):
            field.setMaximumWidth(380)
        periods.addRow("Fiscal year", self.period_fiscal_year)
        periods.addRow("Period name", self.period_name)
        periods.addRow("Start (YYYY-MM-DD)", self.period_start)
        periods.addRow("End (YYYY-MM-DD)", self.period_end)
        period_save = QPushButton("Add accounting period")
        period_save.clicked.connect(self.save_period)
        periods.addRow("", period_save)
        self.period_select = QComboBox()
        close_period_button = QPushButton("Close period")
        close_period_button.clicked.connect(self.close_selected_period)
        reopen_period_button = QPushButton("Reopen period")
        reopen_period_button.clicked.connect(self.reopen_selected_period)
        period_actions = QHBoxLayout()
        period_actions.addWidget(self.period_select)
        period_actions.addWidget(close_period_button)
        period_actions.addWidget(reopen_period_button)
        periods.addRow("Period status", period_actions)
        layout.addWidget(periods_group)

        self.fiscal_period_table = QTableWidget()
        table_label = QLabel("Fiscal years and periods")
        table_label.setStyleSheet("font-weight: 600;")
        layout.addWidget(table_label)
        layout.addWidget(self.fiscal_period_table)

        self.message = QLabel("")
        layout.addWidget(self.message)
        layout.addStretch()
        scroll.setWidget(content)
        root_layout.addWidget(scroll)
        self.load_organization()
        self.refresh_fiscal_periods()

    def refresh_fiscal_periods(self):
        current = self.period_fiscal_year.currentData()
        self.period_fiscal_year.clear()
        with get_connection() as conn:
            years = conn.execute(
                "SELECT fiscal_year_id, year_name, start_date, end_date, status FROM fiscal_years ORDER BY start_date"
            ).fetchall()
            periods = conn.execute("""
                SELECT p.period_id, p.period_name, p.start_date, p.end_date, p.status, f.year_name
                FROM accounting_periods p
                JOIN fiscal_years f ON f.fiscal_year_id=p.fiscal_year_id
                ORDER BY f.start_date, p.start_date
            """).fetchall()
        for year in years:
            self.period_fiscal_year.addItem(
                f"{year['year_name']} ({year['start_date']} to {year['end_date']})",
                year["fiscal_year_id"],
            )
        index = self.period_fiscal_year.findData(current)
        if index >= 0:
            self.period_fiscal_year.setCurrentIndex(index)
        rows = [dict(row) for row in periods]
        fill_table(self.fiscal_period_table, rows, [
            ("Fiscal year", "year_name"), ("Period", "period_name"),
            ("Start", "start_date"), ("End", "end_date"), ("Status", "status"),
        ])
        period_current = getattr(self.period_select, "currentData", lambda: None)()
        self.period_select.clear()
        for period in periods:
            self.period_select.addItem(
                f"{period['year_name']} — {period['period_name']} ({period['status']})",
                period["period_id"],
            )
        index = self.period_select.findData(period_current)
        if index >= 0:
            self.period_select.setCurrentIndex(index)

    def close_selected_period(self):
        period_id = self.period_select.currentData()
        if not period_id:
            self.show_message("Select an accounting period.", True)
            return
        try:
            close_period(period_id)
        except Exception as exc:
            self.show_message(str(exc), True)
            return
        self.show_message("Accounting period closed.")
        self.refresh_fiscal_periods()

    def reopen_selected_period(self):
        period_id = self.period_select.currentData()
        if not period_id:
            self.show_message("Select an accounting period.", True)
            return
        try:
            reopen_period(period_id)
        except Exception as exc:
            self.show_message(str(exc), True)
            return
        self.show_message("Accounting period reopened.")
        self.refresh_fiscal_periods()

    def show_message(self, text, error=False):
        self.message.setText(text)
        self.message.setStyleSheet(
            "color: #b42318;" if error else "color: #067647;"
        )

    def load_organization(self):
        with get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM organization_settings WHERE organization_id=1"
            ).fetchone()
        if row:
            self.organization_name.setText(row["organization_name"] or "")
            self.pan.setText(row["pan_number"] or "")
            self.address.setText(row["address"] or "")
            self.phone.setText(row["phone"] or "")
            self.email.setText(row["email"] or "")

    def save_organization(self):
        if not self.organization_name.text().strip():
            self.show_message("Organization name is required.", True)
            return
        try:
            with get_connection() as conn:
                with conn:
                    conn.execute("""
                        INSERT INTO organization_settings
                        (organization_id, organization_name, pan_number, address, phone, email)
                        VALUES (1, ?, ?, ?, ?, ?)
                        ON CONFLICT(organization_id) DO UPDATE SET
                            organization_name=excluded.organization_name,
                            pan_number=excluded.pan_number,
                            address=excluded.address,
                            phone=excluded.phone,
                            email=excluded.email
                    """, (
                        self.organization_name.text().strip(),
                        self.pan.text().strip() or None,
                        self.address.text().strip() or None,
                        self.phone.text().strip() or None,
                        self.email.text().strip() or None,
                    ))
        except Exception as exc:
            self.show_message(str(exc), True)
            return
        self.show_message("Organization settings saved.")

    def save_fiscal_year(self):
        try:
            date.fromisoformat(self.fiscal_start.text().strip())
            date.fromisoformat(self.fiscal_end.text().strip())
            if not self.fiscal_name.text().strip():
                raise ValueError("Fiscal year name is required.")
            with get_connection() as conn:
                with conn:
                    conn.execute("""
                        INSERT INTO fiscal_years
                        (year_name, start_date, end_date, status)
                        VALUES (?, ?, ?, 'OPEN')
                    """, (
                        self.fiscal_name.text().strip(),
                        self.fiscal_start.text().strip(),
                        self.fiscal_end.text().strip(),
                    ))
        except Exception as exc:
            self.show_message(str(exc), True)
            return
        self.show_message("Fiscal year added.")
        self.refresh_fiscal_periods()

    def save_period(self):
        try:
            date.fromisoformat(self.period_start.text().strip())
            date.fromisoformat(self.period_end.text().strip())
            if not self.period_name.text().strip():
                raise ValueError("Period name is required.")
            fiscal_year_id = self.period_fiscal_year.currentData()
            if not fiscal_year_id:
                raise ValueError("Select a fiscal year.")
            with get_connection() as conn:
                with conn:
                    conn.execute("""
                        INSERT INTO accounting_periods
                        (fiscal_year_id, period_name, start_date, end_date, status)
                        VALUES (?, ?, ?, ?, 'OPEN')
                    """, (
                        fiscal_year_id,
                        self.period_name.text().strip(),
                        self.period_start.text().strip(),
                        self.period_end.text().strip(),
                    ))
        except Exception as exc:
            self.show_message(str(exc), True)
            return
        self.show_message("Accounting period added.")
        self.refresh_fiscal_periods()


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
        settings = SettingsWidget()
        journal_register = JournalRegisterWidget()
        cash_bank = CashBankWidget()
        financial_statements = FinancialStatementsWidget()
        aging = AgingWidget()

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
            ("Journal Register", journal_register),
            ("Cash / Bank", cash_bank),
            ("Financial Statements", financial_statements),
            ("Document Aging", aging),
            ("Settings", settings),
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
            journal.exit_read_only(),
            nav.setCurrentRow(0),
            journal.load_draft(entry_id),
        )
        CHANGES.parties_changed.connect(party_history.load_parties)
        CHANGES.parties_changed.connect(journal.refresh_selectors)
        CHANGES.accounts_changed.connect(journal.refresh_selectors)
        CHANGES.open_party_history.connect(
            lambda party_id, context:
            (nav.setCurrentRow(pages.index(("Party History", party_history))),
             party_history.navigate(party_id, context))
        )
        CHANGES.open_account_ledger.connect(
            lambda account_id, context:
            (nav.setCurrentRow(pages.index(("Ledger", ledger))),
             ledger.navigate(account_id, context))
        )
        CHANGES.draft_updated.connect(
            lambda: nav.setCurrentRow(pages.index(("Draft Entries", drafts)))
        )
        CHANGES.open_posted_journal.connect(
            lambda entry_id, return_tab: (
                journal.exit_read_only(),
                nav.setCurrentRow(pages.index(("Journal", journal))),
                journal.load_posted_entry(entry_id, return_tab),
            )
        )
        CHANGES.open_page.connect(
            lambda page_name: (
                journal.exit_read_only(),
                nav.setCurrentRow(pages.index((page_name, dict(pages)[page_name]))),
            )
        )
        CHANGES.open_journal_register.connect(
            lambda: (
                journal.exit_read_only(),
                nav.setCurrentRow(pages.index(("Journal Register", journal_register))),
                journal_register.refresh(),
            )
        )
        self.setCentralWidget(root)
        self.setStyleSheet("""
            QWidget { background: #f4f7fb; color: #172033; font-size: 13px; }
            QListWidget#navigation { background: #172033; color: #dce5f2; border: none; padding-top: 12px; }
            QListWidget#navigation::item { padding: 11px 14px; border-radius: 6px; margin: 2px 8px; }
            QListWidget#navigation::item:selected { background: #2f6fbb; color: white; }
            QLineEdit, QComboBox { background: #ffffff; border: 1px solid #c8d3e1; border-radius: 5px; padding: 5px 7px; min-height: 22px; selection-background-color: #bdd7f5; }
            QLineEdit:focus, QComboBox:focus { border: 2px solid #2f6fbb; }
            QTableWidget { background: white; border: 1px solid #d8e0ea; gridline-color: #e7ecf3; alternate-background-color: #f9fbfe; }
            QHeaderView::section { background: #eaf0f7; border: none; border-bottom: 1px solid #cbd6e4; padding: 7px; font-weight: 600; color: #253450; }
            QPushButton { background: #ffffff; border: 1px solid #bdcadb; border-radius: 5px; padding: 7px 12px; color: #24324a; }
            QPushButton:hover { background: #eaf3ff; border-color: #2f6fbb; }
            QPushButton:pressed { background: #dceaff; }
            QCheckBox { spacing: 6px; }
            QLabel { background: transparent; }
            QLabel#statusMessage[state="success"] { color: #067647; padding: 6px 8px; }
            QLabel#statusMessage[state="error"] { color: #b42318; padding: 6px 8px; }
            QTableWidget::item:selected { background: #dceaff; color: #172033; }
            QTableWidget::item:hover { background: #eef5fc; }
        """)


def main():
    initialize_database()
    seed_database()
    app = QApplication(sys.argv)

    qdarktheme.setup_theme("auto")

    window = MainWindow()
    window.resize(1050, 700)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
