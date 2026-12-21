# JournalPy Implementation Checklist

Status: `[x]` implemented, `[ ]` to introduce, `[-]` deferred.

## Foundation

- [x] Local SQLite database
- [x] Foreign-key enforcement
- [x] Integer-paisa monetary storage
- [x] Additive starter seed data
- [x] Explicit full database clear/reinitialize
- [ ] Schema migration framework for evolving installations
- [ ] Configurable/portable application database location

## Accounts and parties

- [x] Chart of accounts list/create/edit
- [x] Searchable account selectors
- [x] Party create/list/roles
- [x] Party transaction history
- [ ] Full account archive/deactivate workflow
- [ ] Account hierarchy cycle enforcement at database boundary
- [ ] Party edit/archive
- [ ] Party identifications UI
- [ ] Party subledger/control-account configuration

## Journals

- [x] Draft journal creation
- [x] Balanced debit/credit validation
- [x] Draft post
- [x] Draft list/edit/delete
- [x] Unified journal particulars area with account and optional party search
- [ ] Voucher numbering
- [ ] Journal reversals/corrections
- [ ] Journal templates

## Reports and exports

- [x] Trial balance
- [x] Account/general ledger display
- [ ] General ledger filters/report formatting
- [x] CSV export
- [x] JSON export
- [x] XLSX export
- [-] NFRS statutory reports

## GUI

- [x] PySide6 application shell
- [x] Accounts tab
- [x] Parties tab
- [x] Journal tab
- [x] Draft Entries tab
- [x] Ledger tab
- [x] Party History tab
- [x] Trial Balance tab
- [ ] Settings/fiscal-period UI
- [ ] Consistent validation/error presentation

## CLI

- [x] Separate CLI entry point
- [x] Initialization, seeding, and clear commands
- [x] Demo journal seed count/reset options
- [ ] Complete account/party/draft command coverage
- [ ] Stable machine-readable output

## Testing and operations

- [x] Basic journal and MVP service tests
- [ ] Broad GUI/service test coverage
- [ ] Backup/restore
- [ ] Packaging/distribution
- [ ] User documentation

## Nepal/NFRS

- [-] Research applicable Nepal/NFRS headings
- [-] Map report headings to current data
- [-] Implement statutory final accounts
