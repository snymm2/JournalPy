# JournalPy Implementation Checklist

Status: `[x]` implemented, `[ ]` to introduce, `[-]` deferred.

## Foundation

- [x] Local SQLite database
- [x] Foreign-key enforcement
- [x] Integer-paisa monetary storage
- [x] Additive starter seed data
- [x] Explicit full database clear/reinitialize
- [x] Lightweight forward-only schema migration runner
- [ ] Configurable/portable application database location

## Accounts and parties

- [x] Chart of accounts list/create/edit
- [x] Searchable account selectors
- [x] Party create/list/roles
- [x] Independent multi-role party assignment (customer and supplier roles may coexist)
- [x] Party transaction history
- [x] Party History role/control-account filtering
- [x] Party edit/details
- [x] Party-to-account and account-to-party navigation
- [ ] Party identifications edit UI
- [ ] Full account archive/deactivate workflow
- [ ] Account hierarchy cycle enforcement at database boundary
- [ ] Party archive
- [x] Party subledger/control-account configuration

## Journals

- [x] Draft journal creation
- [x] Balanced debit/credit validation
- [x] Draft post
- [x] Draft list/edit/delete
- [x] Unified journal particulars area with account and optional party search
- [x] Unified account/party particulars resolver
- [x] Dual-role party particulars presented as separate role/control-account choices
- [x] Settings/fiscal-period UI
- [x] Accounting-period close/reopen controls
- [x] Inline validation/error presentation
- [x] Voucher numbering
- [x] Automatic type/year voucher numbering when voucher is blank or "-"; manual vouchers remain supported
- [x] Journal reversal drafts/corrections foundation
- [ ] Journal templates

## Reports and exports

- [x] Trial balance
- [x] Account/general ledger display
- [x] Ledger party links to Party History
- [x] Party History account links to Ledger
- [x] Trial Balance account drill-down
- [x] Journal Register
- [x] Journal Register entry detail drill-down in read-only Journal tab
- [x] Journal Register text search
- [x] Read-only Journal to Journal Register return clears the Journal tab
- [x] Read-only posted-entry return targets originating page
- [x] Interactive table columns replace fixed link-column sizing where appropriate
- [x] Compact Journal Register icon actions with tooltips
- [x] Ledger account-name column and larger shared table rows
- [x] Ledger counterpart-account column and voucher detail links
- [x] Direct control-account particulars do not implicitly attach parties
- [x] Direct AR/AP UI particulars regression test
- [x] Exact direct-account autocomplete selection prevents stale party data
- [x] Demo Cash→AR direct and party-linked templates verified separately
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
- [x] Draft post success/error feedback in-page without success modal
- [x] Semantic table selection/hover and status styling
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
- [x] Dual-role particulars and Party History tests
- [x] Draft post feedback and party-role UI tests
- [x] Journal UI lifecycle tests
- [x] Voucher numbering tests
- [x] Trial balance and ledger report tests
- [x] Additional core report, aging, export, and Milestone 1 tests
- [x] Varied deterministic demo journal seed tests
- [x] Demo parties assigned to control accounts instead of revenue/expense accounts
- [x] Demo seeds include party-linked and direct AR/AP control-account entries
- [ ] Additional report/navigation test coverage
- [ ] Broad GUI/service test coverage
- [ ] pytest-qt rapid navigation/row lifecycle regressions
- [x] Backup/restore service and CLI
- [ ] Backup/restore GUI
- [ ] Packaging/distribution
- [ ] User documentation

## Nepal/NFRS

- [-] Research applicable Nepal/NFRS headings
- [-] Map report headings to current data
- [-] Implement statutory final accounts
