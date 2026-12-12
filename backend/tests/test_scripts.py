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
