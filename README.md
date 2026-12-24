# JournalPy

JournalPy is a local double-entry accounting application for one user and one machine. It uses Python, SQLite, PySide6, and integer paisa for currency storage.

## MVP features

- Organization settings, chart of accounts, fiscal years, and periods
- Draft and posted journal entries
- Accounts and business parties
- Party transaction history
- Account ledger and trial balance
- Draft edit/delete/post workflow
- Read-only posted-entry drill-down from Journal Register and Ledger
- Journal Register text search and Ledger voucher links
- Party/role/control-account mappings
- CSV, JSON, and XLSX exports
- Separate argparse CLI

NFRS/Nepal statutory reporting is deferred until requirements and heading research are complete.

## Setup

Requires Python 3.10+.

```powershell
python -m pip install -r requirements.txt
python cli.py init
python cli.py seed
```

## Run

GUI:

```powershell
python -m ui.app
```

CLI help:

```powershell
python cli.py --help
```

Reset and seed 100 demo posted journals:

```powershell
python cli.py seed --reset --demo-entries 100
```

`seed --reset` deletes existing application data. Use only when destructive reset is intended.

## Tests

```powershell
python -m pytest -q
```

Prefer focused tests while iterating, then run the full suite:

```powershell
python -m pytest tests/test_ui_journal.py tests/test_reports.py -q
python -m pytest -q
python -m compileall -q .
```

The suite combines service/database tests, report reconciliation tests, and offscreen Qt widget tests. Temporary databases should be used for database and seed tests. Keep tests independent: initialize or seed only the records required by each case, and avoid relying on the default `data/accounting.db`.

For GUI smoke testing:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
python -c "from PySide6.QtWidgets import QApplication; from PySide6.QtCore import QTimer; import ui.app as m; m.initialize_database(); m.seed_database(demo_entries=6); app=QApplication([]); w=m.MainWindow(); w.show(); QTimer.singleShot(1000, app.quit); app.exec()"
```

For Qt startup validation in a headless environment:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
python -m ui.app
```

## Data

The default database is `data/accounting.db`. Schema source is `database/schema.sql`; [table_definitions.md](table_definitions.md) is the initial schema/reference document and should be kept synchronized with executable schema changes.

Direct account particulars create account-only lines. A party particular resolves the party and its control account and creates an explicitly party-linked line. Demo posted entries are not rewritten automatically; explicitly reset/reseed a development database to replace old demo data.

See [ARCHITECTURE.md](ARCHITECTURE.md), [DATABASE.md](DATABASE.md), [AGENTS.md](AGENTS.md), and [CONTRIBUTING.md](CONTRIBUTING.md).
