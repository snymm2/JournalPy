-- SQLite schema for a single-organization double-entry accounting starter.
-- Monetary amounts are integer paisa.

CREATE TABLE IF NOT EXISTS organization_settings (
    organization_id INTEGER PRIMARY KEY CHECK (organization_id = 1),
    organization_name TEXT NOT NULL,
    pan_number TEXT UNIQUE,
    address TEXT,
    phone TEXT,
    email TEXT,
    currency_code TEXT NOT NULL DEFAULT 'NPR'
);

CREATE TABLE IF NOT EXISTS accounts (
    account_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_code TEXT NOT NULL UNIQUE,
    account_name TEXT NOT NULL,
    account_type TEXT NOT NULL CHECK (
        account_type IN ('ASSET','LIABILITY','EQUITY','INCOME','EXPENSE')
    ),
    parent_account_id INTEGER REFERENCES accounts(account_id) ON DELETE RESTRICT,
    description TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    is_postable INTEGER NOT NULL DEFAULT 1 CHECK (is_postable IN (0,1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (parent_account_id IS NULL OR parent_account_id <> account_id)
);

CREATE TABLE IF NOT EXISTS fiscal_years (
    fiscal_year_id INTEGER PRIMARY KEY AUTOINCREMENT,
    year_name TEXT NOT NULL UNIQUE,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','CLOSED')),
    CHECK (date(start_date) IS NOT NULL),
    CHECK (date(end_date) IS NOT NULL),
    CHECK (date(start_date) <= date(end_date))
);

CREATE TABLE IF NOT EXISTS accounting_periods (
    period_id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year_id INTEGER NOT NULL REFERENCES fiscal_years(fiscal_year_id) ON DELETE RESTRICT,
    period_name TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','CLOSED')),
    UNIQUE (fiscal_year_id, period_name),
    CHECK (date(start_date) IS NOT NULL),
    CHECK (date(end_date) IS NOT NULL),
    CHECK (date(start_date) <= date(end_date))
);

CREATE TABLE IF NOT EXISTS parties (
    party_id INTEGER PRIMARY KEY AUTOINCREMENT,
    party_code TEXT UNIQUE,
    party_name TEXT NOT NULL,
    party_type TEXT NOT NULL CHECK (party_type IN ('INDIVIDUAL','ORGANIZATION')),
    phone TEXT,
    email TEXT,
    address TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS party_roles (
    party_role_id INTEGER PRIMARY KEY AUTOINCREMENT,
    party_id INTEGER NOT NULL REFERENCES parties(party_id) ON DELETE RESTRICT,
    role_type TEXT NOT NULL CHECK (role_type IN ('CUSTOMER','SUPPLIER','EMPLOYEE','OTHER')),
    UNIQUE (party_id, role_type)
);

CREATE TABLE IF NOT EXISTS party_identifications (
    identification_id INTEGER PRIMARY KEY AUTOINCREMENT,
    party_id INTEGER NOT NULL REFERENCES parties(party_id) ON DELETE RESTRICT,
    id_type TEXT NOT NULL,
    id_number TEXT NOT NULL,
    issuing_authority TEXT,
    issue_date TEXT,
    expiry_date TEXT,
    UNIQUE (id_type, id_number)
);

CREATE TABLE IF NOT EXISTS journal_entry_types (
    entry_type_id INTEGER PRIMARY KEY AUTOINCREMENT,
    type_name TEXT NOT NULL UNIQUE,
    voucher_prefix TEXT NOT NULL UNIQUE,
    description TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))
);

CREATE TABLE IF NOT EXISTS journal_entries (
    entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
    voucher_number TEXT NOT NULL UNIQUE,
    entry_date TEXT NOT NULL,
    period_id INTEGER NOT NULL REFERENCES accounting_periods(period_id) ON DELETE RESTRICT,
    entry_type_id INTEGER NOT NULL REFERENCES journal_entry_types(entry_type_id) ON DELETE RESTRICT,
    reversal_of_entry_id INTEGER UNIQUE REFERENCES journal_entries(entry_id) ON DELETE RESTRICT,
    narration TEXT NOT NULL,
    reference_number TEXT,
    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','POSTED')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (date(entry_date) IS NOT NULL),
    CHECK (reversal_of_entry_id IS NULL OR reversal_of_entry_id <> entry_id)
);

CREATE TABLE IF NOT EXISTS journal_entry_lines (
    line_id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_id INTEGER NOT NULL REFERENCES journal_entries(entry_id) ON DELETE RESTRICT,
    account_id INTEGER NOT NULL REFERENCES accounts(account_id) ON DELETE RESTRICT,
    party_id INTEGER REFERENCES parties(party_id) ON DELETE RESTRICT,
    description TEXT,
    debit_paisa INTEGER NOT NULL DEFAULT 0 CHECK (debit_paisa >= 0),
    credit_paisa INTEGER NOT NULL DEFAULT 0 CHECK (credit_paisa >= 0),
    CHECK (
        (debit_paisa > 0 AND credit_paisa = 0)
        OR (credit_paisa > 0 AND debit_paisa = 0)
    )
);

CREATE TABLE IF NOT EXISTS journal_entry_templates (
    template_id INTEGER PRIMARY KEY AUTOINCREMENT,
    template_name TEXT NOT NULL,
    entry_type_id INTEGER NOT NULL REFERENCES journal_entry_types(entry_type_id) ON DELETE RESTRICT,
    description TEXT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))
);

CREATE TABLE IF NOT EXISTS journal_entry_template_lines (
    template_line_id INTEGER PRIMARY KEY AUTOINCREMENT,
    template_id INTEGER NOT NULL REFERENCES journal_entry_templates(template_id) ON DELETE CASCADE,
    account_id INTEGER NOT NULL REFERENCES accounts(account_id) ON DELETE RESTRICT,
    entry_side TEXT NOT NULL CHECK (entry_side IN ('DEBIT','CREDIT')),
    line_description TEXT
);

CREATE INDEX IF NOT EXISTS idx_accounts_parent ON accounts(parent_account_id);
CREATE INDEX IF NOT EXISTS idx_periods_fiscal_year ON accounting_periods(fiscal_year_id);
CREATE INDEX IF NOT EXISTS idx_journal_date ON journal_entries(entry_date);
CREATE INDEX IF NOT EXISTS idx_journal_period ON journal_entries(period_id);
CREATE INDEX IF NOT EXISTS idx_journal_status ON journal_entries(status);
CREATE INDEX IF NOT EXISTS idx_lines_entry ON journal_entry_lines(entry_id);
CREATE INDEX IF NOT EXISTS idx_lines_account ON journal_entry_lines(account_id);
CREATE INDEX IF NOT EXISTS idx_lines_party ON journal_entry_lines(party_id);
CREATE INDEX IF NOT EXISTS idx_parties_name ON parties(party_name);

-- Entries must start as drafts.
CREATE TRIGGER IF NOT EXISTS require_draft_on_insert
BEFORE INSERT ON journal_entries
WHEN NEW.status <> 'DRAFT'
BEGIN
    SELECT RAISE(ABORT, 'New entries must start as DRAFT');
END;

-- Validate accounting rules when posting a draft.
CREATE TRIGGER IF NOT EXISTS validate_journal_before_posting
BEFORE UPDATE OF status ON journal_entries
WHEN NEW.status = 'POSTED' AND OLD.status = 'DRAFT'
BEGIN
    SELECT CASE WHEN (
        SELECT COUNT(*) FROM journal_entry_lines WHERE entry_id = NEW.entry_id
    ) < 2 THEN RAISE(ABORT, 'Journal requires at least two lines') END;

    SELECT CASE WHEN (
        SELECT COALESCE(SUM(debit_paisa), 0)
        FROM journal_entry_lines WHERE entry_id = NEW.entry_id
    ) <> (
        SELECT COALESCE(SUM(credit_paisa), 0)
        FROM journal_entry_lines WHERE entry_id = NEW.entry_id
    ) THEN RAISE(ABORT, 'Journal entry is not balanced') END;

    SELECT CASE WHEN (
        SELECT COALESCE(SUM(debit_paisa), 0)
        FROM journal_entry_lines WHERE entry_id = NEW.entry_id
    ) <= 0 THEN RAISE(ABORT, 'Journal entry cannot be empty') END;

    SELECT CASE WHEN NOT EXISTS (
        SELECT 1
        FROM accounting_periods p
        JOIN fiscal_years f ON f.fiscal_year_id = p.fiscal_year_id
        WHERE p.period_id = NEW.period_id
          AND p.status = 'OPEN'
          AND f.status = 'OPEN'
          AND date(NEW.entry_date) BETWEEN date(p.start_date) AND date(p.end_date)
    ) THEN RAISE(ABORT, 'Invalid or closed accounting period') END;

    SELECT CASE WHEN EXISTS (
        SELECT 1
        FROM journal_entry_lines l
        JOIN accounts a ON a.account_id = l.account_id
        WHERE l.entry_id = NEW.entry_id
          AND (a.is_active = 0 OR a.is_postable = 0)
    ) THEN RAISE(ABORT, 'Invalid or inactive account') END;

    SELECT CASE WHEN EXISTS (
        SELECT 1
        FROM journal_entry_lines l
        JOIN parties p ON p.party_id = l.party_id
        WHERE l.entry_id = NEW.entry_id AND p.is_active = 0
    ) THEN RAISE(ABORT, 'Inactive party cannot be used') END;

    SELECT CASE WHEN NEW.reversal_of_entry_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM journal_entries original
        WHERE original.entry_id = NEW.reversal_of_entry_id
          AND original.status = 'POSTED'
    ) THEN RAISE(ABORT, 'Original entry must be posted') END;
END;

-- Posted headers are immutable.
CREATE TRIGGER IF NOT EXISTS prevent_posted_header_update
BEFORE UPDATE ON journal_entries
WHEN OLD.status = 'POSTED'
BEGIN
    SELECT RAISE(ABORT, 'Posted entries cannot be modified');
END;

CREATE TRIGGER IF NOT EXISTS prevent_posted_header_delete
BEFORE DELETE ON journal_entries
WHEN OLD.status = 'POSTED'
BEGIN
    SELECT RAISE(ABORT, 'Posted entries cannot be deleted');
END;

-- Protect posted lines, including attempts to move a line to another entry.
CREATE TRIGGER IF NOT EXISTS prevent_posted_line_insert
BEFORE INSERT ON journal_entry_lines
WHEN (SELECT status FROM journal_entries WHERE entry_id = NEW.entry_id) = 'POSTED'
BEGIN
    SELECT RAISE(ABORT, 'Cannot add lines to posted entries');
END;

CREATE TRIGGER IF NOT EXISTS prevent_posted_line_update
BEFORE UPDATE ON journal_entry_lines
WHEN
    (SELECT status FROM journal_entries WHERE entry_id = OLD.entry_id) = 'POSTED'
    OR
    (SELECT status FROM journal_entries WHERE entry_id = NEW.entry_id) = 'POSTED'
BEGIN
    SELECT RAISE(ABORT, 'Cannot modify posted journal lines');
END;

CREATE TRIGGER IF NOT EXISTS prevent_posted_line_delete
BEFORE DELETE ON journal_entry_lines
WHEN (SELECT status FROM journal_entries WHERE entry_id = OLD.entry_id) = 'POSTED'
BEGIN
    SELECT RAISE(ABORT, 'Cannot delete posted journal lines');
END;

-- Prevent direct self-parenting. Application must also prevent longer cycles.
CREATE TRIGGER IF NOT EXISTS prevent_account_self_parent
BEFORE UPDATE OF parent_account_id ON accounts
WHEN NEW.parent_account_id = NEW.account_id
BEGIN
    SELECT RAISE(ABORT, 'Account cannot be its own parent');
END;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    description TEXT
);

CREATE TRIGGER IF NOT EXISTS prevent_account_self_parent_insert
BEFORE INSERT ON accounts
WHEN NEW.parent_account_id = NEW.account_id
BEGIN
    SELECT RAISE(ABORT, 'Account cannot be its own parent');
END;

-- Periods must fit inside their fiscal year and may not overlap.
CREATE TRIGGER IF NOT EXISTS validate_accounting_period_insert
BEFORE INSERT ON accounting_periods
BEGIN
    SELECT CASE WHEN NOT EXISTS (
        SELECT 1 FROM fiscal_years f
        WHERE f.fiscal_year_id = NEW.fiscal_year_id
          AND date(NEW.start_date) >= date(f.start_date)
          AND date(NEW.end_date) <= date(f.end_date)
    ) THEN RAISE(ABORT, 'Period is outside its fiscal year') END;

    SELECT CASE WHEN EXISTS (
        SELECT 1 FROM accounting_periods p
        WHERE p.fiscal_year_id = NEW.fiscal_year_id
          AND date(NEW.start_date) <= date(p.end_date)
          AND date(NEW.end_date) >= date(p.start_date)
    ) THEN RAISE(ABORT, 'Accounting periods may not overlap') END;
END;

CREATE TRIGGER IF NOT EXISTS validate_accounting_period_update
BEFORE UPDATE OF fiscal_year_id, start_date, end_date ON accounting_periods
BEGIN
    SELECT CASE WHEN NOT EXISTS (
        SELECT 1 FROM fiscal_years f
        WHERE f.fiscal_year_id = NEW.fiscal_year_id
          AND date(NEW.start_date) >= date(f.start_date)
          AND date(NEW.end_date) <= date(f.end_date)
    ) THEN RAISE(ABORT, 'Period is outside its fiscal year') END;

    SELECT CASE WHEN EXISTS (
        SELECT 1 FROM accounting_periods p
        WHERE p.period_id <> OLD.period_id
          AND p.fiscal_year_id = NEW.fiscal_year_id
          AND date(NEW.start_date) <= date(p.end_date)
          AND date(NEW.end_date) >= date(p.start_date)
    ) THEN RAISE(ABORT, 'Accounting periods may not overlap') END;
END;

CREATE TABLE IF NOT EXISTS party_control_mappings (
    mapping_id INTEGER PRIMARY KEY AUTOINCREMENT,
    role_type TEXT NOT NULL UNIQUE
        CHECK (role_type IN ('CUSTOMER','SUPPLIER','EMPLOYEE','OTHER')),
    account_id INTEGER NOT NULL REFERENCES accounts(account_id) ON DELETE RESTRICT,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))
);

CREATE TABLE IF NOT EXISTS party_control_overrides (
    party_id INTEGER NOT NULL REFERENCES parties(party_id) ON DELETE CASCADE,
    role_type TEXT NOT NULL
        CHECK (role_type IN ('CUSTOMER','SUPPLIER','EMPLOYEE','OTHER')),
    account_id INTEGER NOT NULL REFERENCES accounts(account_id) ON DELETE RESTRICT,
    PRIMARY KEY (party_id, role_type)
);

CREATE TABLE IF NOT EXISTS accounting_documents (
    document_id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_type TEXT NOT NULL CHECK (document_type IN ('INVOICE','BILL','CREDIT_NOTE','PAYMENT','OTHER')),
    document_number TEXT,
    party_id INTEGER REFERENCES parties(party_id) ON DELETE RESTRICT,
    document_date TEXT NOT NULL,
    due_date TEXT,
    currency_code TEXT NOT NULL DEFAULT 'NPR',
    original_paisa INTEGER NOT NULL CHECK (original_paisa >= 0),
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','PAID','PART_PAID','VOID')),
    journal_entry_id INTEGER REFERENCES journal_entries(entry_id) ON DELETE RESTRICT,
    CHECK (date(document_date) IS NOT NULL),
    CHECK (due_date IS NULL OR date(due_date) IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS accounting_document_allocations (
    allocation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES accounting_documents(document_id) ON DELETE CASCADE,
    allocated_to_document_id INTEGER REFERENCES accounting_documents(document_id) ON DELETE RESTRICT,
    journal_entry_id INTEGER REFERENCES journal_entries(entry_id) ON DELETE RESTRICT,
    allocated_paisa INTEGER NOT NULL CHECK (allocated_paisa > 0)
);

CREATE INDEX IF NOT EXISTS idx_documents_party ON accounting_documents(party_id);
CREATE INDEX IF NOT EXISTS idx_documents_due ON accounting_documents(due_date);
CREATE INDEX IF NOT EXISTS idx_allocations_document ON accounting_document_allocations(document_id);
