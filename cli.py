import argparse
import json

from database.db import initialize_database, clear_database
from database.seed import seed_database
from reports.exports import export_csv, export_json, export_xlsx
from reports.trial_balance import get_trial_balance, print_trial_balance
from services.journal_service import create_journal_entry, post_journal_entry
from services.party_service import create_party, get_party_transactions, list_parties
from services.period_service import close_period, reopen_period
from services.reversal_service import create_reversal_draft
from services.backup_service import backup_database, restore_database
from database.db import get_connection


def cmd_init(_args):
    initialize_database()
    print("Database initialized.")


def cmd_seed(args):
    seed_database(demo_entries=args.demo_entries, reset=args.reset)
    print(f"Starter records inserted; {args.demo_entries} demo entries requested.")


def cmd_clear(_args):
    clear_database()
    print("Database cleared and reinitialized.")


def cmd_party_add(args):
    party_id = create_party(
        args.name,
        args.party_type,
        args.code,
        args.phone,
        args.email,
        args.address,
        args.roles,
    )
    print(f"Created party #{party_id}.")


def cmd_party_list(_args):
    rows = list_parties()
    for row in rows:
        print(
            f"{row['party_id']:>4}  {row['party_code'] or '-':<12} "
            f"{row['party_name']:<30} {row['party_type']:<12} "
            f"{row['roles'] or '-'}"
        )


def cmd_party_history(args):
    rows = get_party_transactions(args.party_id, args.start_date, args.end_date)
    print("DATE        VOUCHER       ACCOUNT                 DEBIT       CREDIT      RUNNING")
    for row in rows:
        print(
            f"{row['entry_date']} {row['voucher_number']:<13} "
            f"{row['account_code'] + ' ' + row['account_name']:<23} "
            f"{row['debit_paisa']/100:>11,.2f} {row['credit_paisa']/100:>11,.2f} "
            f"{row['running_paisa']/100:>11,.2f}"
        )


def cmd_trial_balance(args):
    rows = get_trial_balance(args.as_of_date)
    print_trial_balance(rows)


def cmd_journal(args):
    with get_connection() as conn:
        period = conn.execute(
            "SELECT period_id FROM accounting_periods WHERE status='OPEN' ORDER BY period_id DESC LIMIT 1"
        ).fetchone()
        entry_type = conn.execute(
            "SELECT entry_type_id FROM journal_entry_types WHERE voucher_prefix=?",
            (args.type_prefix,),
        ).fetchone()

    if not period or not entry_type:
        raise SystemExit("An open period and entry type were required.")

    if args.lines.startswith("["):
        raw_lines = json.loads(args.lines)
    else:
        raw_lines = []
        for record in args.lines.split("|"):
            fields = record.split(":")
            if len(fields) not in (3, 4):
                raise SystemExit("Line format: account_code:debit_paisa:credit_paisa[:party_id]")
            account_code, debit_paisa, credit_paisa = fields[:3]
            raw_lines.append({
                "account_code": account_code,
                "debit_paisa": int(debit_paisa),
                "credit_paisa": int(credit_paisa),
                "party_id": int(fields[3]) if len(fields) == 4 and fields[3] else None,
            })
    lines = []
    with get_connection() as conn:
        for raw in raw_lines:
            account = conn.execute(
                "SELECT account_id FROM accounts WHERE account_code=?",
                (raw["account_code"],),
            ).fetchone()
            if not account:
                raise SystemExit(f"Unknown account code: {raw['account_code']}")
            lines.append({
                "account_id": account["account_id"],
                "party_id": raw.get("party_id"),
                "description": raw.get("description"),
                "debit_paisa": int(raw.get("debit_paisa", 0)),
                "credit_paisa": int(raw.get("credit_paisa", 0)),
            })

    entry_id = create_journal_entry(
        None if args.voucher in ("", "-") else args.voucher,
        args.date,
        period["period_id"],
        entry_type["entry_type_id"],
        args.narration,
        lines,
        args.reference,
    )
    if args.post:
        post_journal_entry(entry_id)
    print(f"Created {'posted' if args.post else 'draft'} journal #{entry_id}.")


def cmd_export(args):
    rows = get_trial_balance(args.as_of_date)
    exporters = {
        "csv": export_csv,
        "json": export_json,
        "xlsx": export_xlsx,
    }
    print(exporters[args.format](rows, args.destination))


def cmd_period(args):
    if args.action == "close":
        close_period(args.period_id)
    else:
        reopen_period(args.period_id)
    print(f"Period #{args.period_id} {args.action}d.")


def cmd_reverse(args):
    entry_id = create_reversal_draft(args.entry_id)
    print(f"Created reversal draft #{entry_id}.")


def cmd_backup(args):
    print(backup_database(args.destination))


def cmd_restore(args):
    if args.confirm != "RESTORE":
        raise SystemExit("Pass --confirm RESTORE to restore.")
    safety = restore_database(args.source)
    print(f"Restored database. Safety backup: {safety}")


def build_parser():
    parser = argparse.ArgumentParser(description="JournalPy local accounting CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init").set_defaults(func=cmd_init)
    seed = sub.add_parser("seed")
    seed.add_argument("--demo-entries", type=int, default=0)
    seed.add_argument("--reset", action="store_true")
    seed.set_defaults(func=cmd_seed)
    sub.add_parser("clear").set_defaults(func=cmd_clear)

    party = sub.add_parser("party")
    party_sub = party.add_subparsers(dest="party_command", required=True)
    party_add = party_sub.add_parser("add")
    party_add.add_argument("name")
    party_add.add_argument("--party-type", choices=["INDIVIDUAL", "ORGANIZATION"], default="ORGANIZATION")
    party_add.add_argument("--code")
    party_add.add_argument("--phone")
    party_add.add_argument("--email")
    party_add.add_argument("--address")
    party_add.add_argument("--role", dest="roles", action="append",
                           choices=["CUSTOMER", "SUPPLIER", "EMPLOYEE", "OTHER"])
    party_add.set_defaults(func=cmd_party_add)
    party_sub.add_parser("list").set_defaults(func=cmd_party_list)
    history = party_sub.add_parser("history")
    history.add_argument("party_id", type=int)
    history.add_argument("--start-date")
    history.add_argument("--end-date")
    history.set_defaults(func=cmd_party_history)

    journal = sub.add_parser("journal")
    journal.add_argument("voucher", help="Voucher number, or '-' to generate automatically")
    journal.add_argument("date")
    journal.add_argument("narration")
    journal.add_argument(
        "lines",
        help="JSON list or pipe-separated account_code:debit:credit[:party_id]",
    )
    journal.add_argument("--type-prefix", default="JV")
    journal.add_argument("--reference")
    journal.add_argument("--post", action="store_true")
    journal.set_defaults(func=cmd_journal)

    tb = sub.add_parser("trial-balance")
    tb.add_argument("as_of_date")
    tb.set_defaults(func=cmd_trial_balance)

    export = sub.add_parser("export")
    export.add_argument("as_of_date")
    export.add_argument("format", choices=["csv", "json", "xlsx"])
    export.add_argument("destination")
    export.set_defaults(func=cmd_export)
    period = sub.add_parser("period")
    period.add_argument("action", choices=["close", "reopen"])
    period.add_argument("period_id", type=int)
    period.set_defaults(func=cmd_period)
    reverse = sub.add_parser("reverse")
    reverse.add_argument("entry_id", type=int)
    reverse.set_defaults(func=cmd_reverse)
    backup = sub.add_parser("backup")
    backup.add_argument("destination")
    backup.set_defaults(func=cmd_backup)
    restore = sub.add_parser("restore")
    restore.add_argument("source")
    restore.add_argument("--confirm", required=True)
    restore.set_defaults(func=cmd_restore)
    return parser


def main():
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
