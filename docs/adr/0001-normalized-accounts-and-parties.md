# ADR 0001: Keep Accounts and Parties Separate

## Status

Accepted

## Context

Accounts represent ledger classifications and parties represent business entities. The same party may have customer and supplier roles, and may relate to several control accounts.

## Decision

Keep `accounts` and `parties` normalized separately. Journal lines reference an account and an optional party.

## Consequences

- Party subledger/control-account behavior requires explicit rules.
- Unified account/party selectors are permitted in UI but must store normalized IDs.
- Subaccount/chart pollution and direct party posting are avoided in the MVP.
