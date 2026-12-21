# JournalPy

JournalPy is a local double-entry accounting application for one user and one machine. It uses Python, SQLite, PySide6, and integer paisa for currency storage.

## MVP features

- Organization settings, chart of accounts, fiscal years, and periods
- Draft and posted journal entries
- Accounts and business parties
- Party transaction history
- Account ledger and trial balance
- Draft edit/delete/post workflow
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

For Qt startup validation in a headless environment:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
python -m ui.app
```

## Data

The default database is `data/accounting.db`. Schema source is `database/schema.sql`; [table_definitions.md](table_definitions.md) is the initial schema/reference document and should be kept synchronized with executable schema changes.

See [ARCHITECTURE.md](ARCHITECTURE.md), [DATABASE.md](DATABASE.md), [AGENTS.md](AGENTS.md), and [CONTRIBUTING.md](CONTRIBUTING.md).
