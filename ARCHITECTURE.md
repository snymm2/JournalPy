# Architecture

## Runtime shape

```text
PySide6 UI / argparse CLI
          |
      services
          |
SQLite connection + schema/triggers
          |
 reports (read-only queries/exports)
```

The UI and CLI should call reusable services instead of duplicating accounting rules.

## Modules

- `database/db.py`: default database path, SQLite connections, initialization, clear.
- `database/schema.sql`: tables, indexes, constraints, triggers.
- `database/seed.py`: additive starter data and optional deterministic demo journals.
- `services/`: account, party, and journal operations.
- `reports/`: trial balance, ledger, party history, exports.
- `ui/app.py`: PySide6 screens and application shell.
- `cli.py`: quick-test and automation commands.

## Journal flow

1. Create a draft header and lines.
2. Application and SQL validate line shape and totals.
3. Edit draft header/lines atomically where supported.
4. Post draft; SQL triggers perform final period/account/party/balance checks.
5. Posted headers and lines are immutable through triggers.

## Party model

Accounts and parties are separate:

- `journal_entry_lines.account_id`: the financial account.
- `journal_entry_lines.party_id`: optional party/subledger dimension.

The UI may unify account and party search for convenient particulars entry, but stores normalized IDs.

## Reports

Reports read posted entries unless explicitly designed otherwise. Monetary display converts integer paisa for presentation; calculations should remain integer-based.

## Startup

Normal startup initializes missing schema objects and seeds starter records. Reset/clear is explicit and destructive.
