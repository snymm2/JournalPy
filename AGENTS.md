# Agent Instructions

## Scope

This repository is a local, single-user Python accounting application. Prefer small, verifiable changes that preserve accounting invariants.

## Architecture

- `database/`: SQLite connection, schema, seeding.
- `services/`: reusable business operations.
- `reports/`: read-only reports and exports.
- `ui/`: PySide6 presentation.
- `cli.py`: argparse entry point for quick testing.
- `tests/`: Python tests.

Keep GUI and CLI presentation thin. Put shared validation and database operations in services or clearly named report modules.

## Accounting invariants

- Store currency in integer paisa; do not introduce floats for persisted/report calculations.
- A journal line must have exactly one positive side (debit or credit).
- A posted entry must be balanced and have at least two lines.
- Preserve draft-only editing and posted-entry immutability unless implementing an explicit reversal/correction workflow.
- Keep database triggers and application validation aligned.
- Use `sqlite3.Row` and parameterized SQL.

## SQLite rules

- Every connection must preserve foreign-key enforcement (`PRAGMA foreign_keys = ON`).
- Schema changes should have a migration plan even though the MVP currently uses schema initialization.
- Do not make normal seeding destructive. `clear_database()`/reset is explicit.
- Test fresh and existing databases; do not assume a clean `data/accounting.db`.

## Party and account model

- Accounts and parties remain separate normalized entities.
- `journal_entry_lines.account_id` is the ledger account.
- `journal_entry_lines.party_id` is optional subledger/entity information.
- Party controls in a journal particulars row should be opt-in; not every journal needs a party.

## Validation

Run the smallest relevant tests, then the suite:

```powershell
python -m pytest tests/test_journal.py
python -m pytest -q
python -m compileall -q .
```

GUI offscreen smoke test:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
python -c "from PySide6.QtWidgets import QApplication; from PySide6.QtCore import QTimer; import ui.app as m; m.initialize_database(); m.seed_database(); app=QApplication([]); w=m.MainWindow(); w.show(); QTimer.singleShot(1000, app.quit); app.exec()"
```

## Change discipline

- Read relevant schema/service/tests before editing.
- Update directly related documentation and TODO status.
- Do not silently change monetary units or account/party semantics.
- Do not add NFRS headings or statutory reports without source-backed scope.
- Avoid destructive commands and reset tooling in normal startup.
