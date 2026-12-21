# ADR 0003: Use PySide6 and Local SQLite

## Status

Accepted

## Context

The initial application is for one user on one machine and needs a desktop interface.

## Decision

Use PySide6 for the desktop GUI and SQLite via Python's `sqlite3` module for local storage.

## Consequences

The application should not depend on connected database services. Packaging/distribution and Qt runtime size remain deployment considerations.
