# Database

## Storage

The default database is `data/accounting.db`. SQLite foreign keys must be enabled on every connection.

## Currency

Money is stored in integer paisa. Convert to NPR only for display/export formatting.

## Core tables

- Organization settings
- Accounts and account hierarchy
- Fiscal years and accounting periods
- Parties, roles, and identifications
- Journal entry types
- Journal headers and lines
- Journal templates

See [table_definitions.md](table_definitions.md) and [database/schema.sql](database/schema.sql).

## Journal invariants

- Lines cannot have negative amounts.
- A line cannot be both debit and credit positive.
- A line must have one positive side and the other at zero.
- Draft entries require at least two lines and balanced totals.
- Posting requires an open period/fiscal year and active/postable accounts.
- Posted entries and lines are protected by triggers.

SQLite triggers are final guards. Services should also validate and convert failures into user-facing errors.

## Period and hierarchy checks

Accounting-period inserts/updates should stay inside fiscal-year bounds and not overlap. Account parent cycles are checked by services and should also be enforced at the database boundary for complete protection.

## Schema changes

There is currently no comprehensive external migration runner. Before changing existing installations, add versioned migrations and test fresh/existing databases. `CREATE TABLE IF NOT EXISTS` alone is not a migration system.

## Seeding/reset

Normal seeding is additive and non-destructive. `clear_database()` and `seed --reset` are explicit destructive operations. Demo journals are deterministic and balanced.
