"""CSV and Excel ingestion for customers and products (data engineering, Day 19; Excel Day 32).

Pipeline
--------
1. **Parse**: UTF-8 CSV (a byte-order mark is allowed) or the first worksheet
   of an Excel .xlsx workbook, with a header row. Column names ignore case and
   surrounding spaces; unknown or missing required columns reject the whole
   file. Rows are numbered as the user sees them: CSV line numbers or
   spreadsheet row numbers.
2. **Normalize**: trim every value, turn empty cells into "not given", and
   read yes/no style booleans.
3. **Validate** each row with the same Pydantic schema the API uses, then
   check references (category by name, supplier by code) and uniqueness:
   against the database and against earlier rows of the same file.
4. **Load**: nothing is written by a dry run. A real run writes every valid
   row in one transaction, but only when the file has no errors, unless the
   caller asked to skip invalid rows.

Every run is recorded in ``import_batches`` with its row counts and errors.
Rows are written through the ORM in the request's session, so each created
record is also in the audit log.
"""
import csv
import io
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.customers import Customer
from app.models.imports import ImportBatch
from app.models.inventory import DEFAULT_LOCATION_CODE, Inventory, InventoryTransaction
from app.models.products import Category, Product, Supplier
from app.schemas.customer import CustomerCreate
from app.schemas.product import ProductCreate
from app.services import xlsx

MAX_ROWS = 5000
MAX_STORED_ERRORS = 500

TRUE_VALUES = {"true", "yes", "y", "1"}
FALSE_VALUES = {"false", "no", "n", "0"}


class FileError(ValueError):
    """The file as a whole cannot be imported (encoding, header, size)."""


@dataclass
class RowError:
    row: int  # 1-based line number in the file (the header is line 1)
    field: str | None
    message: str

    def as_dict(self) -> dict:
        return {"row": self.row, "field": self.field, "message": self.message}


@dataclass
class Outcome:
    total: int = 0
    errors: list[RowError] = field(default_factory=list)
    # (line number, validated record) for rows without errors.
    valid: list[tuple[int, object]] = field(default_factory=list)

    @property
    def rejected_lines(self) -> set[int]:
        return {e.row for e in self.errors}


@dataclass
class Spec:
    required: tuple[str, ...]
    optional: tuple[str, ...]
    validate: Callable[[Session, list[tuple[int, dict]], Outcome], None]
    write: Callable[[Session, list, uuid.UUID | None], None]

    @property
    def columns(self) -> tuple[str, ...]:
        return self.required + self.optional


# --------------------------------------------------------------------------- #
# Parsing and normalizing
# --------------------------------------------------------------------------- #

FILE_TYPES = ("csv", "xlsx")


def parse_csv(content: str, spec: Spec) -> list[tuple[int, dict]]:
    """Rows as (line number, {column: value or None}); raises FileError."""
    if content.startswith("﻿"):
        content = content[1:]
    if not content.strip():
        raise FileError("The file is empty")
    reader = csv.reader(io.StringIO(content, newline=""))

    def records():
        try:
            for cells in reader:
                yield reader.line_num, cells
        except csv.Error as exc:
            line = f" (line {reader.line_num})" if reader.line_num else ""
            raise FileError(f"The file is not valid CSV{line}: {exc}") from exc

    return _table(records(), spec)


def parse_xlsx(content: bytes, spec: Spec) -> list[tuple[int, dict]]:
    """Rows of the first worksheet as (row number, {column: value or None}); raises FileError."""
    try:
        records = xlsx.read_rows(content)
    except xlsx.XlsxError as exc:
        raise FileError(str(exc)) from exc
    if not any(any(c.strip() for c in cells) for _, cells in records):
        raise FileError("The file is empty")
    return _table(iter(records), spec)


def _table(records, spec: Spec) -> list[tuple[int, dict]]:
    """Check the header and build row dictionaries from (line, cells) records."""
    header = None
    for _, cells in records:
        if any(cell.strip() for cell in cells):
            header = cells
            break
    if header is None:
        raise FileError("The file is empty")

    names = [h.strip().lower() for h in header]
    unknown = [h for h in names if h and h not in spec.columns]
    if unknown:
        raise FileError(f"Unknown column(s): {', '.join(unknown)}. Allowed: {', '.join(spec.columns)}")
    duplicated = sorted({h for h in names if h and names.count(h) > 1})
    if duplicated:
        raise FileError(f"Duplicate column(s): {', '.join(duplicated)}")
    missing = [c for c in spec.required if c not in names]
    if missing:
        raise FileError(f"Missing required column(s): {', '.join(missing)}")

    rows: list[tuple[int, dict]] = []
    for line, cells in records:
        if not any(cell.strip() for cell in cells):
            continue  # blank line
        if len(rows) >= MAX_ROWS:
            raise FileError(f"The file has more than {MAX_ROWS} rows; split it into smaller files")
        values = {}
        for index, name in enumerate(names):
            if not name:
                continue
            cell = cells[index].strip() if index < len(cells) else ""
            values[name] = cell or None
        if len(cells) > len(names) and any(c.strip() for c in cells[len(names):]):
            values["__extra__"] = True
        rows.append((line, values))
    if not rows:
        raise FileError("The file has a header but no data rows")
    return rows


def _boolean(value: str | None, default: bool) -> bool | str:
    if value is None:
        return default
    lowered = value.lower()
    if lowered in TRUE_VALUES:
        return True
    if lowered in FALSE_VALUES:
        return False
    return value  # left for the schema to reject


def _schema_errors(line: int, exc: ValidationError) -> list[RowError]:
    errors = []
    for issue in exc.errors():
        location = issue["loc"][0] if issue["loc"] else None
        message = issue["msg"].removeprefix("Value error, ")
        errors.append(RowError(line, str(location) if location is not None else None, message))
    return errors


def _common_checks(line: int, values: dict) -> list[RowError]:
    if values.pop("__extra__", False):
        return [RowError(line, None, "Row has more cells than the header")]
    return []


# --------------------------------------------------------------------------- #
# Customers
# --------------------------------------------------------------------------- #

def _validate_customers(db: Session, rows: list[tuple[int, dict]], outcome: Outcome) -> None:
    codes = [v["customer_code"] for _, v in rows if v.get("customer_code")]
    existing = set(db.scalars(select(Customer.customer_code).where(Customer.customer_code.in_(codes)))) if codes else set()
    seen: dict[str, int] = {}

    for line, values in rows:
        errors = _common_checks(line, values)
        if values.get("customer_type"):
            values["customer_type"] = values["customer_type"].upper()
        is_active = _boolean(values.pop("is_active", None), True)
        try:
            customer = CustomerCreate(**values)
        except ValidationError as exc:
            errors += _schema_errors(line, exc)
            customer = None
        if not isinstance(is_active, bool):
            errors.append(RowError(line, "is_active", "Use true or false"))

        code = values.get("customer_code")
        if code in existing:
            errors.append(RowError(line, "customer_code", "Customer code already exists"))
        elif code in seen:
            errors.append(RowError(line, "customer_code", f"Duplicate of row {seen[code]} in this file"))
        if code:
            seen.setdefault(code, line)

        if errors or customer is None:
            outcome.errors += errors
        else:
            outcome.valid.append((line, (customer, is_active)))


def _write_customers(db: Session, records: list[tuple[CustomerCreate, bool]], user_id: uuid.UUID | None) -> None:
    for customer, is_active in records:
        values = customer.model_dump()
        values["email"] = str(values["email"]) if values["email"] is not None else None
        db.add(Customer(**values, is_active=is_active))


# --------------------------------------------------------------------------- #
# Products
# --------------------------------------------------------------------------- #

def _validate_products(db: Session, rows: list[tuple[int, dict]], outcome: Outcome) -> None:
    categories = {name.lower(): id_ for id_, name in db.execute(select(Category.id, Category.name))}
    suppliers = {code.lower(): id_ for id_, code in db.execute(select(Supplier.id, Supplier.supplier_code))}
    codes = [v["product_code"] for _, v in rows if v.get("product_code")]
    skus = [v["sku"] for _, v in rows if v.get("sku")]
    existing_codes = set(db.scalars(select(Product.product_code).where(Product.product_code.in_(codes)))) if codes else set()
    existing_skus = set(db.scalars(select(Product.sku).where(Product.sku.in_(skus)))) if skus else set()
    seen_codes: dict[str, int] = {}
    seen_skus: dict[str, int] = {}

    for line, values in rows:
        errors = _common_checks(line, values)
        category = values.pop("category", None)
        supplier = values.pop("supplier", None)
        if category is not None:
            if category.lower() in categories:
                values["category_id"] = categories[category.lower()]
            else:
                errors.append(RowError(line, "category", f"Category not found: {category}"))
        if supplier is not None:
            if supplier.lower() in suppliers:
                values["supplier_id"] = suppliers[supplier.lower()]
            else:
                errors.append(RowError(line, "supplier", f"Supplier not found: {supplier}"))
        values["is_active"] = _boolean(values.get("is_active"), True)
        if values.get("quantity_on_hand") is None:
            values["quantity_on_hand"] = 0
        try:
            product = ProductCreate(**values)
        except ValidationError as exc:
            errors += _schema_errors(line, exc)
            product = None

        code, sku = values.get("product_code"), values.get("sku")
        if code in existing_codes:
            errors.append(RowError(line, "product_code", "Product code already exists"))
        elif code in seen_codes:
            errors.append(RowError(line, "product_code", f"Duplicate of row {seen_codes[code]} in this file"))
        if sku in existing_skus:
            errors.append(RowError(line, "sku", "SKU already exists"))
        elif sku and sku in seen_skus:
            errors.append(RowError(line, "sku", f"Duplicate of row {seen_skus[sku]} in this file"))
        if code:
            seen_codes.setdefault(code, line)
        if sku:
            seen_skus.setdefault(sku, line)

        if errors or product is None:
            outcome.errors += errors
        else:
            outcome.valid.append((line, product))


def _write_products(db: Session, records: list[ProductCreate], user_id: uuid.UUID | None) -> None:
    for data in records:
        product = Product(id=uuid.uuid4(), **data.model_dump(exclude={"quantity_on_hand"}))
        product.inventory = [Inventory(location_code=DEFAULT_LOCATION_CODE, quantity_on_hand=data.quantity_on_hand)]
        db.add(product)
        if data.quantity_on_hand:
            db.add(
                InventoryTransaction(
                    product=product,
                    transaction_type="ADJUSTMENT",
                    quantity=data.quantity_on_hand,
                    notes="Opening stock (CSV import)",
                    created_by=user_id,
                )
            )


SPECS: dict[str, Spec] = {
    "customers": Spec(
        required=("customer_code", "customer_type"),
        optional=("company_name", "first_name", "last_name", "email", "phone", "is_active"),
        validate=_validate_customers,
        write=_write_customers,
    ),
    "products": Spec(
        required=("product_code", "name", "unit_price", "cost_price"),
        optional=("description", "category", "supplier", "sku", "quantity_on_hand", "is_active"),
        validate=_validate_products,
        write=_write_products,
    ),
}


# --------------------------------------------------------------------------- #
# Running an import
# --------------------------------------------------------------------------- #

def run_import(
    db: Session,
    resource: str,
    file_name: str,
    content: str | bytes,
    *,
    dry_run: bool,
    skip_invalid: bool,
    user_id: uuid.UUID | None,
    file_type: str = "csv",
) -> ImportBatch:
    """Validate (and unless dry_run, load) a file. Records and commits an ImportBatch.

    ``content`` is the CSV text, or the workbook's bytes when file_type is "xlsx".
    Raises FileError when the file itself is unusable; nothing is recorded then.
    """
    spec = SPECS[resource]
    rows = parse_xlsx(content, spec) if file_type == "xlsx" else parse_csv(content, spec)
    outcome = Outcome(total=len(rows))
    spec.validate(db, rows, outcome)

    can_write = not dry_run and outcome.valid and (skip_invalid or not outcome.errors)
    if can_write:
        spec.write(db, [record for _, record in outcome.valid], user_id)

    if dry_run:
        status = "VALIDATED"
    else:
        status = "IMPORTED" if can_write else "REJECTED"
    batch = ImportBatch(
        id=uuid.uuid4(),
        resource_type=resource,
        file_name=file_name,
        status=status,
        dry_run=dry_run,
        total_rows=outcome.total,
        valid_rows=len(outcome.valid),
        imported_rows=len(outcome.valid) if can_write else 0,
        rejected_rows=len(outcome.rejected_lines),
        errors=[e.as_dict() for e in sorted(outcome.errors, key=lambda e: e.row)[:MAX_STORED_ERRORS]],
        created_by=user_id,
    )
    db.add(batch)
    return batch


def template(resource: str) -> str:
    """The CSV header row for a resource, required columns first."""
    return ",".join(SPECS[resource].columns) + "\n"
