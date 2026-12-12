"""Tests for the command-line tools in backend/scripts (run against the test database)."""
import json

from sqlalchemy import select

from app.models import Customer, ImportBatch
from app.models.audit import AuditLog
from scripts import data_quality_report, import_csv


def write(tmp_path, text, name="customers.csv"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_import_validates_by_default(tmp_path, db, capsys):
    path = write(tmp_path, "customer_code,customer_type\nCLI-001,BUSINESS\n")
    assert import_csv.main(["customers", str(path)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("VALIDATED: customers.csv (customers)")
    assert "rows 1, valid 1, imported 0, rejected 0" in out
    db.expire_all()
    assert db.scalars(select(Customer)).all() == []
    assert db.scalar(select(ImportBatch.status)) == "VALIDATED"


def test_import_commit_attributes_the_user(tmp_path, db, admin, capsys):
    path = write(tmp_path, "customer_code,customer_type\nCLI-002,BUSINESS\n")
    assert import_csv.main(["customers", str(path), "--commit", "--user", admin.email]) == 0
    db.expire_all()
    assert db.scalar(select(Customer.customer_code)) == "CLI-002"
    assert db.scalar(select(ImportBatch.created_by)) == admin.id
    assert db.scalar(select(AuditLog.user_id).where(AuditLog.resource_type == "customers")) == admin.id


def test_import_rejected_rows_exit_1_and_list_errors(tmp_path, db, capsys):
    path = write(tmp_path, "customer_code,customer_type\nCLI-003,BUSINESS\nX,ROBOT\n")
    assert import_csv.main(["customers", str(path), "--commit"]) == 1
    out = capsys.readouterr().out
    assert out.startswith("REJECTED")
    assert "line 3 [customer_code]" in out and "line 3 [customer_type]" in out
    db.expire_all()
    assert db.scalars(select(Customer)).all() == []


def test_import_skip_invalid(tmp_path, db, capsys):
    path = write(tmp_path, "customer_code,customer_type\nCLI-004,BUSINESS\nX,BUSINESS\n")
    assert import_csv.main(["customers", str(path), "--commit", "--skip-invalid"]) == 0
    db.expire_all()
    assert [c.customer_code for c in db.scalars(select(Customer))] == ["CLI-004"]


def test_import_unusable_input_exits_2(tmp_path, capsys):
    assert import_csv.main(["customers", str(tmp_path / "missing.csv")]) == 2
    bad = tmp_path / "latin1.csv"
    bad.write_bytes("customer_code,customer_type\nCLI-É,BUSINESS\n".encode("latin-1"))
    assert import_csv.main(["customers", str(bad)]) == 2
    header = write(tmp_path, "nope\nx\n")
    assert import_csv.main(["customers", str(header)]) == 2
    assert import_csv.main(["customers", str(write(tmp_path, "customer_code,customer_type\nCLI-5,BUSINESS\n")), "--user", "nobody@example.com"]) == 2
    err = capsys.readouterr().err
    assert "File not found" in err and "UTF-8" in err and "Unknown column(s): nope" in err and "No user" in err


def test_quality_report_text_and_exit_codes(make_customer, make_product, capsys):
    assert data_quality_report.main([]) == 0
    assert "checks passed; 0 error(s), 0 warning(s)" in capsys.readouterr().out

    make_customer("CLI-W", company_name=None)
    assert data_quality_report.main([]) == 0  # warnings only
    assert "[WARNING] Business customers without a company name: 1 of 1" in capsys.readouterr().out

    make_product("CLI-P")  # stock without a ledger entry: an error
    assert data_quality_report.main(["--entity", "inventory"]) == 1


def test_quality_report_json(capsys):
    assert data_quality_report.main(["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"]["failed"] == 0


# --------------------------------------------------------------------------- #
# Power BI export (Day 22)
# --------------------------------------------------------------------------- #

def read_csv(path):
    import csv

    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def test_export_writes_every_view_and_the_scores(tmp_path, db, make_customer, make_product, capsys):
    from datetime import datetime, timezone
    from decimal import Decimal

    from app.models import Order, OrderItem
    from scripts import export_bi

    customer = make_customer("C-EXP", company_name="Export Co")
    product = make_product("P-EXP", cost_price="4.00")
    for day, total in (("2026-03-01", "40.00"), ("2026-03-11", "60.00")):
        order = Order(
            order_number=f"EXP-{day}",
            customer_id=customer.id,
            order_status="DELIVERED",
            order_date=datetime.fromisoformat(f"{day}T10:00:00").replace(tzinfo=timezone.utc),
            subtotal=Decimal(total),
            total_amount=Decimal(total),
        )
        order.items.append(OrderItem(product_id=product.id, position=1, quantity=2, unit_price=Decimal(total) / 2, line_total=Decimal(total)))
        db.add(order)
    db.commit()

    out = tmp_path / "bi"
    assert export_bi.main(["--out", str(out), "--as-of", "2026-03-31"]) == 0
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["as_of"] == "2026-03-31"
    files = {f["file"]: f for f in manifest["files"]}
    assert len(files) == 14 and {"fact_orders.csv", "dim_date.csv", "customer_rfm.csv", "customer_churn.csv"} <= set(files)
    for name, entry in files.items():
        assert len(read_csv(out / name)) == entry["rows"], name
    assert (out / "fact_orders.csv").read_bytes().startswith(b"\xef\xbb\xbf")  # BOM for Excel

    orders = read_csv(out / "fact_orders.csv")
    assert sorted((o["order_number"], o["total_amount"], o["is_cancelled"], o["order_date_key"]) for o in orders) == [
        ("EXP-2026-03-01", "40.00", "false", "20260301"),
        ("EXP-2026-03-11", "60.00", "false", "20260311"),
    ]
    lines = read_csv(out / "fact_order_lines.csv")
    assert sorted(line["estimated_margin"] for line in lines) == ["32.00", "52.00"]
    rfm = read_csv(out / "customer_rfm.csv")
    assert [(r["customer_code"], r["frequency"], r["monetary"], r["recency_days"]) for r in rfm] == [("C-EXP", "2", "100.00", "20")]
    churn = read_csv(out / "customer_churn.csv")
    assert churn[0]["customer_code"] == "C-EXP" and churn[0]["expected_gap_days"] == "10.0"
    assert "Exported 14 files" in capsys.readouterr().out


def test_export_on_an_empty_database_explains_missing_scores(tmp_path, db, capsys):
    from scripts import export_bi

    assert export_bi.main(["--out", str(tmp_path)]) == 0
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    churn = next(f for f in manifest["files"] if f["file"] == "customer_churn.csv")
    assert churn["rows"] == 0 and churn["note"] == "No customer has ordered yet."
    assert read_csv(tmp_path / "customer_rfm.csv") == []
    assert (tmp_path / "customer_rfm.csv").read_text(encoding="utf-8-sig").startswith("customer_id,customer_code,name,")
    assert "(No customer has ordered yet.)" in capsys.readouterr().out
