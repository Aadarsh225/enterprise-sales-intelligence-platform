"""Data-quality checks over the live business data (Day 19).

Each check is one SQL query for the records that break a rule. A report lists
every check with how many records were examined, how many fail, and up to
SAMPLE_SIZE examples so a user can go and fix them. Nothing is estimated and
nothing is changed: the checks only read.

Severity
--------
- error: the data contradicts itself (totals that do not add up, overpaid
  orders, stock that disagrees with its ledger).
- warning: the record is valid but incomplete or suspicious (no contact
  details, price below cost, duplicate emails).
"""
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.models.customers import Customer
from app.models.inventory import DEFAULT_LOCATION_CODE, Inventory, InventoryTransaction
from app.models.organization import Department, Employee
from app.models.products import Product
from app.models.sales import Order, OrderItem, Payment

SAMPLE_SIZE = 5


@dataclass(frozen=True)
class Check:
    id: str
    entity: str
    severity: str
    title: str
    description: str
    # Rows of (id, label) for the failing records, without ORDER BY or LIMIT.
    failing: Callable[[], Select]
    # The records examined (a select of one count).
    examined: Callable[[], Select]


def _customer_label():
    return func.concat(Customer.customer_code, " – ", func.coalesce(Customer.company_name, func.concat_ws(" ", Customer.first_name, Customer.last_name)))


def _product_label():
    return func.concat(Product.product_code, " – ", Product.name)


def _paid_by_order():
    return (
        select(Payment.order_id, func.sum(Payment.amount).label("paid"))
        .where(Payment.payment_status == "COMPLETED")
        .group_by(Payment.order_id)
        .subquery()
    )


def _lines_by_order():
    return (
        select(OrderItem.order_id, func.sum(OrderItem.line_total).label("lines"), func.count().label("n"))
        .group_by(OrderItem.order_id)
        .subquery()
    )


def _ledger_by_product():
    return (
        select(InventoryTransaction.product_id, func.sum(InventoryTransaction.quantity).label("moved"))
        .group_by(InventoryTransaction.product_id)
        .subquery()
    )


def _duplicate_emails():
    return (
        select(func.lower(Customer.email).label("email"))
        .where(Customer.email.is_not(None))
        .group_by(func.lower(Customer.email))
        .having(func.count() > 1)
        .subquery()
    )


def _count(model):
    return lambda: select(func.count()).select_from(model)


def _orders_failing_paid():
    paid = _paid_by_order()
    return (
        select(Order.id, Order.order_number)
        .join(paid, paid.c.order_id == Order.id)
        .where(paid.c.paid > Order.total_amount)
    )


def _orders_total_mismatch():
    lines = _lines_by_order()
    return (
        select(Order.id, Order.order_number)
        .outerjoin(lines, lines.c.order_id == Order.id)
        .where(
            or_(
                Order.total_amount != Order.subtotal - Order.discount_amount + Order.tax_amount,
                Order.subtotal != func.coalesce(lines.c.lines, 0),
            )
        )
    )


def _orders_without_items():
    lines = _lines_by_order()
    return select(Order.id, Order.order_number).outerjoin(lines, lines.c.order_id == Order.id).where(lines.c.order_id.is_(None))


def _delivered_unpaid():
    paid = _paid_by_order()
    return (
        select(Order.id, Order.order_number)
        .outerjoin(paid, paid.c.order_id == Order.id)
        .where(Order.order_status == "DELIVERED", func.coalesce(paid.c.paid, 0) < Order.total_amount)
    )


def _stock_vs_ledger():
    ledger = _ledger_by_product()
    return (
        select(Product.id, _product_label())
        .join(Inventory, and_(Inventory.product_id == Product.id, Inventory.location_code == DEFAULT_LOCATION_CODE))
        .outerjoin(ledger, ledger.c.product_id == Product.id)
        .where(Inventory.quantity_on_hand != func.coalesce(ledger.c.moved, 0))
    )


def _duplicate_email_customers():
    duplicates = _duplicate_emails()
    return select(Customer.id, func.concat(_customer_label(), " <", Customer.email, ">")).join(
        duplicates, duplicates.c.email == func.lower(Customer.email)
    )


CHECKS: tuple[Check, ...] = (
    # Customers
    Check(
        "customers_business_without_company",
        "customers",
        "warning",
        "Business customers without a company name",
        "Business customers should have a company name for invoices and reports.",
        lambda: select(Customer.id, Customer.customer_code).where(
            Customer.customer_type == "BUSINESS", func.coalesce(func.trim(Customer.company_name), "") == ""
        ),
        lambda: select(func.count()).select_from(Customer).where(Customer.customer_type == "BUSINESS"),
    ),
    Check(
        "customers_individual_without_name",
        "customers",
        "warning",
        "Individual customers without a name",
        "Individual customers should have a first or last name.",
        lambda: select(Customer.id, Customer.customer_code).where(
            Customer.customer_type == "INDIVIDUAL",
            func.coalesce(func.trim(Customer.first_name), "") == "",
            func.coalesce(func.trim(Customer.last_name), "") == "",
        ),
        lambda: select(func.count()).select_from(Customer).where(Customer.customer_type == "INDIVIDUAL"),
    ),
    Check(
        "customers_without_contact",
        "customers",
        "warning",
        "Customers without an email or phone",
        "Active customers with no way to contact them.",
        lambda: select(Customer.id, _customer_label()).where(
            Customer.is_active.is_(True), Customer.email.is_(None), Customer.phone.is_(None)
        ),
        lambda: select(func.count()).select_from(Customer).where(Customer.is_active.is_(True)),
    ),
    Check(
        "customers_duplicate_email",
        "customers",
        "warning",
        "Customers sharing an email address",
        "The same email (ignoring case) on several customers often means a duplicate record.",
        _duplicate_email_customers,
        lambda: select(func.count()).select_from(Customer).where(Customer.email.is_not(None)),
    ),
    # Products
    Check(
        "products_price_below_cost",
        "products",
        "warning",
        "Products priced below cost",
        "Active products whose unit price is lower than their cost price sell at a loss.",
        lambda: select(Product.id, _product_label()).where(Product.is_active.is_(True), Product.unit_price < Product.cost_price),
        lambda: select(func.count()).select_from(Product).where(Product.is_active.is_(True)),
    ),
    Check(
        "products_without_category",
        "products",
        "warning",
        "Products without a category",
        "Uncategorized products are left out of category reports.",
        lambda: select(Product.id, _product_label()).where(Product.category_id.is_(None)),
        _count(Product),
    ),
    Check(
        "products_without_supplier",
        "products",
        "warning",
        "Products without a supplier",
        "Products with no supplier cannot be reordered from anyone.",
        lambda: select(Product.id, _product_label()).where(Product.supplier_id.is_(None)),
        _count(Product),
    ),
    Check(
        "products_inactive_with_stock",
        "products",
        "warning",
        "Inactive products still holding stock",
        "Stock of products that can no longer be sold.",
        lambda: select(Product.id, _product_label())
        .join(Inventory, Inventory.product_id == Product.id)
        .where(Product.is_active.is_(False), Inventory.quantity_on_hand > 0),
        lambda: select(func.count()).select_from(Product).where(Product.is_active.is_(False)),
    ),
    # Inventory
    Check(
        "inventory_ledger_mismatch",
        "inventory",
        "error",
        "Stock that differs from its movement history",
        "Stock on hand should equal the sum of the product's ledger movements. Products created before the "
        "ledger existed (Day 15) need an opening-stock adjustment.",
        _stock_vs_ledger,
        _count(Product),
    ),
    # Orders and payments
    Check(
        "orders_total_mismatch",
        "orders",
        "error",
        "Orders whose totals do not add up",
        "Subtotal should equal the sum of the lines, and total should equal subtotal − discount + tax.",
        _orders_total_mismatch,
        _count(Order),
    ),
    Check(
        "orders_without_items",
        "orders",
        "error",
        "Orders without items",
        "Every order should have at least one line.",
        _orders_without_items,
        _count(Order),
    ),
    Check(
        "orders_overpaid",
        "orders",
        "error",
        "Orders paid more than their total",
        "Completed payments exceed the order total.",
        _orders_failing_paid,
        _count(Order),
    ),
    Check(
        "orders_delivered_unpaid",
        "orders",
        "warning",
        "Delivered orders not paid in full",
        "Delivered orders with an open balance.",
        _delivered_unpaid,
        lambda: select(func.count()).select_from(Order).where(Order.order_status == "DELIVERED"),
    ),
    # Organization
    Check(
        "employees_in_inactive_department",
        "employees",
        "warning",
        "Active employees in inactive departments",
        "Move these employees to an active department or deactivate them.",
        lambda: select(Employee.id, func.concat(Employee.employee_code, " – ", Employee.first_name, " ", Employee.last_name))
        .join(Department, Department.id == Employee.department_id)
        .where(Employee.is_active.is_(True), Department.is_active.is_(False)),
        lambda: select(func.count()).select_from(Employee).where(Employee.is_active.is_(True)),
    ),
)

CHECK_IDS = tuple(check.id for check in CHECKS)
ENTITIES = tuple(dict.fromkeys(check.entity for check in CHECKS))


def run_check(db: Session, check: Check) -> dict:
    failing = check.failing().subquery()
    count = db.scalar(select(func.count()).select_from(failing))
    columns = list(failing.c)
    sample = db.execute(select(*columns).order_by(columns[1], columns[0]).limit(SAMPLE_SIZE)).all() if count else []
    return {
        "id": check.id,
        "entity": check.entity,
        "severity": check.severity,
        "title": check.title,
        "description": check.description,
        "examined": db.scalar(check.examined()),
        "failing": count,
        "passed": count == 0,
        "sample": [{"id": str(row[0]), "label": row[1]} for row in sample],
    }


def report(db: Session, entity: str | None = None) -> dict:
    results = [run_check(db, check) for check in CHECKS if entity is None or check.entity == entity]
    return {
        "summary": {
            "checks": len(results),
            "passed": sum(r["passed"] for r in results),
            "failed": sum(not r["passed"] for r in results),
            "errors": sum(r["failing"] for r in results if r["severity"] == "error"),
            "warnings": sum(r["failing"] for r in results if r["severity"] == "warning"),
        },
        "checks": results,
    }
