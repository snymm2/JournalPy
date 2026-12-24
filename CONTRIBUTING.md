# Contributing

## Environment

Python 3.10+ is recommended.

```powershell
python -m pip install -r requirements.txt
```

## Commands

Initialize/seed:

```powershell
python cli.py init
python cli.py seed
```

Run GUI:

```powershell
python -m ui.app
```

Run tests:

```powershell
python -m pytest -q
python -m compileall -q .
```

Recommended test strategy:

- Put SQLite/service rules in temporary-database unittest or pytest cases.
- Put report calculations in report-service tests using small deterministic fixtures.
- Put widget lifecycle and navigation behavior in offscreen Qt tests.
- Keep seed tests focused on seed invariants, not the default application database.
- Run targeted tests during implementation, then the complete suite and offscreen smoke test.
- Test posted-entry immutability and direct-account versus party-linked particulars explicitly.

## Change workflow

1. Read relevant schema, service, report, UI, and tests.
2. Keep changes scoped; update directly related docs and [TODO.md](TODO.md).
3. Add focused tests for behavior introduced or fixed.
4. Run targeted tests, then the suite.
5. Smoke-test CLI and GUI for presentation changes.

## Accounting changes

Preserve integer-paisa calculations and journal invariants. Database triggers and application validation should agree. Do not change posted-entry semantics casually.

## Destructive operations

Reset/clear operations delete application data. They must remain explicit and should not run during normal startup or import.

## Dependencies

Update `requirements.txt` for runtime dependencies and explain why a dependency is required. GUI and export smoke tests should be included for major dependency changes.
