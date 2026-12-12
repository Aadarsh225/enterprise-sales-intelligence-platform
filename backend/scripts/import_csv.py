"""Validate or load a CSV file of customers or products from the command line.

Usage (from backend/, with the virtual environment active):

    python -m scripts.import_csv customers path/to/customers.csv            # validate only
    python -m scripts.import_csv products products.csv --commit             # load if every row is valid
    python -m scripts.import_csv products products.csv --commit --skip-invalid
    python -m scripts.import_csv customers c.csv --commit --user admin@example.com

Uses the database configured in backend/.env (DATABASE_URL / DB_*), the same
rules as POST /imports/{resource}, and records the run in import_batches.
Created records are written to the audit log, attributed to --user if given.

Exit codes: 0 validated or imported, 1 rows rejected, 2 unusable file or arguments.
"""
import argparse
import sys
from pathlib import Path

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.identity import User
from app.services import ingest
from app.services.audit import set_audit_context


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m scripts.import_csv", description=__doc__.split("\n\n")[0])
    parser.add_argument("resource", choices=sorted(ingest.SPECS))
    parser.add_argument("file", type=Path)
    parser.add_argument("--commit", action="store_true", help="write the rows (default: validate only)")
    parser.add_argument("--skip-invalid", action="store_true", help="with --commit, load the valid rows even if others fail")
    parser.add_argument("--user", metavar="EMAIL", help="attribute the import to this existing user")
    parser.add_argument("--max-errors", type=int, default=20, help="errors to print (default 20)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        content = args.file.read_bytes().decode("utf-8")
    except FileNotFoundError:
        print(f"File not found: {args.file}", file=sys.stderr)
        return 2
    except UnicodeDecodeError:
        print("The file must be UTF-8 encoded", file=sys.stderr)
        return 2

    with SessionLocal() as db:
        user_id = None
        if args.user:
            user_id = db.scalar(select(User.id).where(User.email == args.user))
            if user_id is None:
                print(f"No user with email {args.user}", file=sys.stderr)
                return 2
        set_audit_context(db, user_id, None)
        try:
            batch = ingest.run_import(
                db,
                args.resource,
                args.file.name[:255],
                content,
                dry_run=not args.commit,
                skip_invalid=args.skip_invalid,
                user_id=user_id,
            )
        except ingest.FileError as exc:
            print(f"Cannot import {args.file.name}: {exc}", file=sys.stderr)
            return 2
        db.commit()

        print(f"{batch.status}: {args.file.name} ({batch.resource_type})")
        print(
            f"  rows {batch.total_rows}, valid {batch.valid_rows}, "
            f"imported {batch.imported_rows}, rejected {batch.rejected_rows}"
        )
        for error in batch.errors[: args.max_errors]:
            field = f" [{error['field']}]" if error["field"] else ""
            print(f"  line {error['row']}{field}: {error['message']}")
        if len(batch.errors) > args.max_errors:
            print(f"  ... and {len(batch.errors) - args.max_errors} more")
        print(f"  import id {batch.id}")
        return 1 if batch.rejected_rows and batch.status != "IMPORTED" else 0


if __name__ == "__main__":
    sys.exit(main())
