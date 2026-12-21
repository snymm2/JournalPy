# ADR 0002: Store Currency in Integer Paisa

## Status

Accepted

## Context

Floating-point arithmetic can introduce rounding and comparison errors in accounting data.

## Decision

Store currency amounts as integer paisa and convert for display/export only.

## Consequences

UI/report code must avoid floating-point calculations for persisted totals. Currency display and export formatting need explicit conversion.
