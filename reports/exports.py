import csv
import json
from pathlib import Path


def export_csv(rows, destination):
    rows = [dict(row) for row in rows]
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as handle:
        if not rows:
            return str(destination)
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return str(destination)


def export_json(rows, destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps([dict(row) for row in rows], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return str(destination)


def export_xlsx(rows, destination, sheet_name="Report"):
    from openpyxl import Workbook

    rows = [dict(row) for row in rows]
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_name[:31]
    if rows:
        headers = list(rows[0].keys())
        sheet.append(headers)
        for row in rows:
            sheet.append([row.get(header) for header in headers])
    workbook.save(destination)
    return str(destination)
