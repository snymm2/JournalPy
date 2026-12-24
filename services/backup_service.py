import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from database.db import DB_PATH


def _validate_database(path):
    conn = sqlite3.connect(path)
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise ValueError("Database integrity check failed.")
        conn.execute("PRAGMA foreign_keys = ON")
        violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise ValueError("Database foreign-key check failed.")
    finally:
        conn.close()


def backup_database(destination, source=DB_PATH):
    source = Path(source)
    destination = Path(destination)
    if not source.exists():
        raise ValueError("Source database does not exist.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    _validate_database(source)
    source_conn = sqlite3.connect(source)
    destination_conn = sqlite3.connect(destination)
    try:
        source_conn.backup(destination_conn)
    finally:
        destination_conn.close()
        source_conn.close()
    _validate_database(destination)
    return str(destination)


def restore_database(source, destination=DB_PATH):
    source = Path(source)
    destination = Path(destination)
    if not source.exists():
        raise ValueError("Restore source does not exist.")
    if source.resolve() == destination.resolve():
        raise ValueError("Restore source and destination must be different.")
    _validate_database(source)

    destination.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    safety = destination.with_name(
        f"{destination.stem}.safety-{timestamp}-{uuid.uuid4().hex[:8]}{destination.suffix}"
    )
    if destination.exists():
        backup_database(safety, destination)

    temp = destination.with_name(f".{destination.name}.restore-{uuid.uuid4().hex}.tmp")
    source_conn = sqlite3.connect(source)
    temp_conn = sqlite3.connect(temp)
    try:
        source_conn.backup(temp_conn)
    finally:
        temp_conn.close()
        source_conn.close()
    _validate_database(temp)
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(destination) + suffix)
        if sidecar.exists():
            sidecar.unlink()
    temp.replace(destination)
    _validate_database(destination)
    return str(safety)
