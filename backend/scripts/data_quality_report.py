"""Print the data-quality report for the configured database.

Usage (from backend/, with the virtual environment active):

    python -m scripts.data_quality_report                 # every check
    python -m scripts.data_quality_report --entity orders
    python -m scripts.data_quality_report --json          # machine-readable

Read-only. Exit code 1 when any error-severity check fails, so the report can
gate a pipeline; warnings alone exit 0.
"""
import argparse
import json
import sys

from app.db.session import SessionLocal
from app.services import data_quality


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.data_quality_report", description=__doc__.split("\n\n")[0])
    parser.add_argument("--entity", choices=data_quality.ENTITIES)
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)

    with SessionLocal() as db:
        result = data_quality.report(db, args.entity)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        summary = result["summary"]
        print(f"{summary['passed']}/{summary['checks']} checks passed; {summary['errors']} error(s), {summary['warnings']} warning(s)")
        for check in result["checks"]:
            mark = "PASS" if check["passed"] else check["severity"].upper()
            print(f"[{mark:7}] {check['title']}: {check['failing']} of {check['examined']}")
            for sample in check["sample"]:
                print(f"            - {sample['label']}")
    return 1 if result["summary"]["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
