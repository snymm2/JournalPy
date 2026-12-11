# Table Definitions

## A. Organization Settings

### Table: organization_settings

| Column | Type | Constraints |
| --- | --- | --- |
| organization_id | INTEGER | PK, always 1 |
| organization_name | TEXT | NOT NULL |
| pan_number |	TEXT | UNIQUE, nullable |
| address |	TEXT | Nullable |
| phone |	TEXT | Nullable |
| email |	TEXT | Nullable |
| currency_code | TEXT | NOT NULL, default NPR |

## B. Chart of Accounts

### Table: accounts

| Column | Type | Constraints |
| --- | --- | --- |
| account_id | INTEGER | PK |
| account_code | TEXT | UNIQUE, NOT NULL |
| account_name | TEXT | NOT NULL |
| account_type | TEXT | NOT NULL |
| parent_account_id | INTEGER | FK → accounts |
| description | TEXT | Nullable |
| is_active | INTEGER | Default 1 |
| is_postable | INTEGER | Default 1 |
| created_at | TEXT | NOT NULL |

## C. Fiscal Years

### Table: fiscal_years

| Column | Type | Constraints |
| --- | --- | --- |
| fiscal_year_id | INTEGER | PK |
| year_name | TEXT | UNIQUE, NOT NULL |
| start_date | TEXT | NOT NULL |
| end_date | TEXT | NOT NULL |
| status | TEXT | OPEN / CLOSED |

## D. Accounting Periods

### Table: accounting_periods

| Column | Type | Constraints |
| --- | --- | --- |
| period_id | INTEGER | PK |
| fiscal_year_id | INTEGER | FK |
| period_name | TEXT | NOT NULL |
| start_date | TEXT | NOT NULL |
| end_date | TEXT | NOT NULL |
| status | TEXT | OPEN / CLOSED |

## E. Parties

### Table: parties

| Column | Type | Constraints |
| --- | --- | --- |
| party_id | INTEGER | PK |
| party_code | TEXT | UNIQUE |
| party_name | TEXT | NOT NULL |
| party_type | TEXT | INDIVIDUAL / ORGANIZATION |
| phone | TEXT | Nullable |
| email | TEXT | Nullable |
| address | TEXT | Nullable |
| is_active | INTEGER | Default 1 |
| created_at | TEXT | NOT NULL |

### Table: party_roles

| Column | Type | Constraints |
| --- | --- | --- |
| party_role_id | INTEGER | PK |
| party_id | INTEGER | FK → parties |
| role_type | TEXT | CUSTOMER / SUPPLIER / EMPLOYEE / OTHER |

Table: party_identifications

| Column | Type | Constraints |
| --- | --- | --- |
| identification_id | INTEGER | PK |
| party_id | INTEGER | FK → parties |
| id_type | TEXT | NOT NULL |
| id_number | TEXT | NOT NULL |
| issuing_authority | TEXT | Nullable |
| issue_date | TEXT | Nullable |
| expiry_date | TEXT | Nullable |

## F. Journal Entry Types

### Table: journal_entry_types

| Column | Type | Constraints |
| --- | --- | --- |
| entry_type_id | INTEGER | PK |
| type_name | TEXT | UNIQUE, NOT NULL |
| voucher_prefix | TEXT | UNIQUE, NOT NULL |
| description | TEXT | Nullable |
| is_active | INTEGER | Default 1 |

## G. Journal Entries

### Table: journal_entries

| Column | Type | Constraints |
| --- | --- | --- |
| entry_id | INTEGER | PK |
| voucher_number | TEXT | UNIQUE, NOT NULL |
| entry_date | TEXT | NOT NULL |
| period_id | INTEGER | FK → accounting_periods |
| entry_type_id | INTEGER | FK → journal_entry_types |
| reversal_of_entry_id | INTEGER | FK → journal_entries, nullable, UNIQUE |
| narration | TEXT | NOT NULL |
| reference_number | TEXT | Nullable |
| status | TEXT | DRAFT / POSTED |
| created_at | TEXT | NOT NULL |
| updated_at | TEXT | NOT NULL |

## H. Journal Entry Lines

### Table: journal_entry_lines

| Column | Type | Constraints |
| --- | --- | --- |
| line_id | INTEGER | PK |
| entry_id | INTEGER | FK → journal_entries |
| account_id | INTEGER | FK → accounts |
| party_id | INTEGER | FK → parties, nullable |
| description | TEXT | Nullable |
| debit_paisa | INTEGER | Default 0 |
| credit_paisa | INTEGER | Default 0 |

The database must enforce:
-   Debit and credit cannot both be positive.
-   Debit and credit cannot both be zero.
-   Amounts cannot be negative.
-   Account must be active and postable when posting.

## I. Journal Entry Templates (Optional)

### Table: journal_entry_templates

| Column | Type | Constraints |
| --- | --- | --- |
| template_id | INTEGER | PK |
| template_name | TEXT | NOT NULL |
| entry_type_id | INTEGER | FK |
| description | TEXT | Nullable |
| is_active | INTEGER | Default 1 |

### Table: journal_entry_template_lines

| Column | Type | Constraints |
| --- | --- | --- |
| template_line_id | INTEGER | PK |
| template_id | INTEGER | FK |
| account_id | INTEGER | FK |
| entry_side | TEXT | DEBIT / CREDIT |
| line_description | TEXT | Nullable |

# Relationships and Cardinality

| Parent | Child | Relationship |
| --- | --- | --- |
| Accounts | Accounts | One-to-many |
| Fiscal Years | Accounting Periods | One-to-many |
| Accounting Periods | Journal Entries | One-to-many |
| Journal Entry Types | Journal Entries | One-to-many |
| Journal Entries | Journal Entry Lines | One-to-many |
| Accounts | Journal Entry Lines | One-to-many |
| Parties | Journal Entry Lines | One-to-many, optional |
| Parties | Party Roles | One-to-many |
| Parties | Party Identifications | One-to-many |
| Journal Entry Types | Templates | One-to-many |
| Templates | Template Lines | One-to-many |
| Accounts | Template Lines | One-to-many |
| Journal Entries | Reversal Entries | One-to-one, optional |

