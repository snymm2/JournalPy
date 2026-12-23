# Developer Setup and Supported Versions

## Supported baseline

JournalPy is currently developed and tested with:

- Python 3.14 on Windows
- PySide6 6.12
- pytest 9
- pytest-qt 4.5
- openpyxl 3.1

The application should be treated as Python 3.10+ / PySide6 6.8+ compatible unless a later change documents a higher minimum.

## Setup

```powershell
python -m pip install -r requirements.txt
python cli.py init
python cli.py seed
```

## Test configuration

`pytest.ini` sets the test directory and PySide6 Qt API. `conftest.py` sets an offscreen Qt platform for headless runs.

```powershell
python -m pytest -q
python -m compileall -q .
```

GUI smoke test:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
python -c "from PySide6.QtWidgets import QApplication; from PySide6.QtCore import QTimer; import ui.app as m; m.initialize_database(); m.seed_database(); app=QApplication([]); w=m.MainWindow(); w.show(); QTimer.singleShot(1000, app.quit); app.exec()"
```

## Compatibility policy

Add or remove supported versions based on CI and explicit smoke runs, not only package metadata. Record Python/PySide/pytest versions in release notes and update this file when minimums change.
