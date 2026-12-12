"""Export the Power BI dataset to CSV files.

Usage (from backend/, with the virtual environment active):

    python -m scripts.export_bi --out ..\\bi-export
    python -m scripts.export_bi --out ..\\bi-export --as-of 2026-12-31

Writes one CSV per view in the ``bi`` schema, plus the scores computed in
Python that have no SQL view:

- ``customer_rfm.csv``: RFM scores and segments (see docs/analytics.md);
- ``customer_churn.csv``: churn risk (see docs/predictive-insights.md);

and ``manifest.json`` listing every file with its row count. Everything is
read in one read-only, repeatable-read transaction, so the files are a
consistent snapshot. Files are UTF-8 with a byte-order mark so Excel also
reads names correctly; Power BI handles either. Existing files of the same
name are replaced; nothing else in the folder is touched.

Use the CSV files when Power BI cannot reach the database directly; with a
direct connection, use the views instead (docs/power-bi.md).
"""
import argparse
import csv
import json
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.services import rfm
from app.services.analytics import today_utc
from app.services.ml import churn

RFM_COLUMNS = (
    "customer_id", "customer_code", "name", "last_order_date", "recency_days", "frequency", "monetary",
    "r_score", "f_score", "m_score", "rfm_score", "segment",
)
CHURN_COLUMNS = (
    "customer_id", "customer_code", "name", "orders", "order_days", "monetary", "last_order_day",
    "days_since_last_order", "expected_gap_days", "expected_next_order", "days_overdue", "churn_risk", "risk_level",
)


def cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def write_csv(path: Path, columns: list[str], rows) -> int:
    count = 0
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([cell(v) for v in row])
            count += 1
    return count


def bi_views(db: Session) -> list[str]:
    return list(
        db.scalars(text("SELECT table_name FROM information_schema.views WHERE table_schema = 'bi' ORDER BY table_name"))
    )


def export(db: Session, out: Path, as_of: date) -> dict:
    db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
    files = []
    views = bi_views(db)
    if not views:
        raise SystemExit("The bi schema has no views. Run `alembic upgrade head` first.")
    for name in views:
        result = db.execute(text(f'SELECT * FROM bi."{name}" ORDER BY 1'))
        rows = write_csv(out / f"{name}.csv", list(result.keys()), result)
        files.append({"file": f"{name}.csv", "source": f"bi.{name}", "rows": rows})

    scores = rfm.score_customers(db, as_of)
    rows = write_csv(out / "customer_rfm.csv", list(RFM_COLUMNS), ([c[k] for k in RFM_COLUMNS] for c in scores))
    files.append({"file": "customer_rfm.csv", "source": "RFM segmentation", "rows": rows})

    risk = churn.score(db, as_of)
    rows = write_csv(out / "customer_churn.csv", list(CHURN_COLUMNS), ([c[k] for k in CHURN_COLUMNS] for c in risk["customers"]))
    files.append({"file": "customer_churn.csv", "source": "Churn risk model", "rows": rows, "note": risk["reason"]})

    manifest = {
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": as_of.isoformat(),
        "files": files,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.export_bi", description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", required=True, type=Path, help="folder to write the CSV files to (created if missing)")
    parser.add_argument("--as-of", type=date.fromisoformat, default=None, help="reference day for RFM and churn (UTC); default today")
    args = parser.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as db:
        manifest = export(db, args.out, args.as_of or today_utc())
        db.rollback()

    for f in manifest["files"]:
        note = f" ({f['note']})" if f.get("note") else ""
        print(f"{f['file']:32} {f['rows']:>8} rows{note}")
    print(f"Exported {len(manifest['files'])} files to {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
