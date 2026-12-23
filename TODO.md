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
- [x] Party edit/details
- [x] Party-to-account and account-to-party navigation
- [ ] Party identifications edit UI
- [ ] Full account archive/deactivate workflow
- [ ] Account hierarchy cycle enforcement at database boundary
- [ ] Party archive
- [ ] Party subledger/control-account configuration

## Journals

- [x] Draft journal creation
- [x] Balanced debit/credit validation
- [x] Draft post
- [x] Draft list/edit/delete
- [x] Unified journal particulars area with account and optional party search
- [x] Unified account/party particulars resolver
- [x] Settings/fiscal-period UI
- [x] Inline validation/error presentation
- [ ] Voucher numbering
- [x] Automatic type/year voucher numbering when voucher is blank or "-"; manual vouchers remain supported
- [ ] Journal reversals/corrections
- [ ] Journal templates

## Reports and exports

- [x] Trial balance
- [x] Account/general ledger display
- [x] Ledger party links to Party History
- [x] Party History account links to Ledger
- [x] Trial Balance account drill-down
- [x] Journal Register
- [x] Cash/Bank Book
- [x] Accounts Receivable / Accounts Payable summaries
- [x] Profit and Loss
- [x] Balance Sheet
- [x] Document/party aging foundation
- [ ] Invoice allocation workflow
- [ ] Cash flow
- [ ] Cash-flow mapping groundwork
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
- [x] Settings/fiscal-period tab
- [x] Journal Register tab
- [x] Cash/Bank tab
- [x] Consistent journal/settings inline validation/error presentation
- [ ] Consistent validation across remaining screens

## CLI

- [x] Separate CLI entry point
- [x] Initialization, seeding, and clear commands
- [x] Demo journal seed count/reset options
- [ ] Complete account/party/draft command coverage
- [ ] Stable machine-readable output

## Testing and operations

- [x] Basic journal and MVP service tests
- [x] Particulars resolver tests
- [x] Journal UI lifecycle tests
- [x] Voucher numbering tests
- [x] Trial balance and ledger report tests
- [ ] Additional report and navigation tests
- [ ] Broad GUI/service test coverage
- [ ] pytest-qt rapid navigation/row lifecycle regressions
- [ ] Backup/restore
- [ ] Packaging/distribution
- [ ] User documentation

## Nepal/NFRS

- [-] Research applicable Nepal/NFRS headings
- [-] Map report headings to current data
- [-] Implement statutory final accounts
