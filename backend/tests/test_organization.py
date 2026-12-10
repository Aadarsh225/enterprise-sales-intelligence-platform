"""Tests for departments, employees, sales targets and the salesperson on orders.

Access rules: RULES["employees"] (also used by departments) and
RULES["sales-targets"] in test_permissions.py.
"""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.core.config import settings
from app.main import app
from app.models import Order
from tests.test_permissions import ALL_ROLES, RULES

API = settings.API_V1_PREFIX
client = TestClient(app)
MISSING_ID = "00000000-0000-4000-8000-000000000999"


def department(headers, name="Sales", **fields):
    response = client.post(f"{API}/departments", json={"name": name, **fields}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def employee_body(department_id, code="EMP-001", email="dana@example.com", **fields) -> dict:
    return {
        "employee_code": code,
        "department_id": department_id,
        "first_name": "Dana",
        "last_name": "Seller",
        "email": email,
        "hire_date": "2024-01-15",
        **fields,
    }


def employee(headers, department_id, code="EMP-001", email="dana@example.com", **fields):
    response = client.post(f"{API}/employees", json=employee_body(department_id, code, email, **fields), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def order_body(customer, product, salesperson_id=None, quantity=1, **extra) -> dict:
    body = {
        "customer_id": str(customer.id),
        "items": [{"product_id": str(product.id), "quantity": quantity, "unit_price": "100.00"}],
        "shipping_address": "1 Market Street",
        "billing_address": "1 Market Street",
        **extra,
    }
    if salesperson_id is not None:
        body["salesperson_id"] = salesperson_id
    return body


def month_start(today: date | None = None) -> date:
    return (today or datetime.now(timezone.utc).date()).replace(day=1)


# --------------------------------------------------------------------------- #
# Departments
# --------------------------------------------------------------------------- #

def test_department_crud(admin_headers):
    created = department(admin_headers, "Sales", description="Field sales")
    assert created["name"] == "Sales" and created["employee_count"] == 0 and created["is_active"] is True

    updated = client.put(
        f"{API}/departments/{created['id']}", json={"name": "Inside Sales", "is_active": False}, headers=admin_headers
    ).json()["data"]
    assert updated["name"] == "Inside Sales" and updated["is_active"] is False and updated["description"] is None

    assert client.get(f"{API}/departments/{created['id']}", headers=admin_headers).json()["data"]["name"] == "Inside Sales"
    assert client.delete(f"{API}/departments/{created['id']}", headers=admin_headers).status_code == 200
    assert client.get(f"{API}/departments/{created['id']}", headers=admin_headers).status_code == 404


def test_departments_are_sorted_and_count_employees(admin_headers):
    sales = department(admin_headers, "sales")
    department(admin_headers, "Accounts")
    employee(admin_headers, sales["id"])

    rows = client.get(f"{API}/departments", headers=admin_headers).json()["data"]
    assert [(d["name"], d["employee_count"]) for d in rows] == [("Accounts", 0), ("sales", 1)]


def test_department_names_are_unique_ignoring_case(admin_headers):
    department(admin_headers, "Sales")
    response = client.post(f"{API}/departments", json={"name": "SALES"}, headers=admin_headers)
    assert response.status_code == 409
    assert response.json()["detail"] == "Department name already exists"


def test_department_with_employees_or_targets_cannot_be_deleted(admin_headers):
    staffed = department(admin_headers, "Staffed")
    employee(admin_headers, staffed["id"])
    targeted = department(admin_headers, "Targeted")
    client.post(
        f"{API}/sales-targets",
        json={"department_id": targeted["id"], "target_period": "2026-01-01", "target_amount": "10.00"},
        headers=admin_headers,
    )

    for d in (staffed, targeted):
        response = client.delete(f"{API}/departments/{d['id']}", headers=admin_headers)
        assert response.status_code == 409
        assert response.json()["detail"] == "Department has employees or sales targets and cannot be deleted"


@pytest.mark.parametrize("body", [{"name": "A"}, {"name": "x" * 101}, {}, {"name": "Ok", "description": "x" * 256}])
def test_invalid_department_returns_422(admin_headers, body):
    assert client.post(f"{API}/departments", json=body, headers=admin_headers).status_code == 422


# --------------------------------------------------------------------------- #
# Employees
# --------------------------------------------------------------------------- #

def test_employee_crud(admin_headers):
    sales = department(admin_headers, "Sales")
    support = department(admin_headers, "Support")

    created = employee(admin_headers, sales["id"], email="Dana@Example.com", job_title="Account Executive", phone="555-0100")
    assert created["employee_code"] == "EMP-001"
    assert created["full_name"] == "Dana Seller"
    assert created["email"] == "dana@example.com"  # stored in lower case
    assert created["department_name"] == "Sales"
    assert created["hire_date"] == "2024-01-15"
    assert created["is_active"] is True

    response = client.put(
        f"{API}/employees/{created['id']}",
        json=employee_body(support["id"], job_title="Team Lead", is_active=False),
        headers=admin_headers,
    )
    assert response.status_code == 200
    updated = response.json()["data"]
    assert updated["department_name"] == "Support" and updated["job_title"] == "Team Lead" and updated["is_active"] is False
    assert updated["phone"] is None

    assert client.delete(f"{API}/employees/{created['id']}", headers=admin_headers).status_code == 200
    assert client.get(f"{API}/employees/{created['id']}", headers=admin_headers).status_code == 404


def test_employees_filter_by_department_and_status(admin_headers):
    sales = department(admin_headers, "Sales")
    support = department(admin_headers, "Support")
    employee(admin_headers, sales["id"], "EMP-B", "b@example.com")
    employee(admin_headers, sales["id"], "EMP-A", "a@example.com", is_active=False)
    employee(admin_headers, support["id"], "EMP-C", "c@example.com")

    def codes(**params):
        return [e["employee_code"] for e in client.get(f"{API}/employees", params=params, headers=admin_headers).json()["data"]]

    assert codes() == ["EMP-A", "EMP-B", "EMP-C"]
    assert codes(department_id=sales["id"]) == ["EMP-A", "EMP-B"]
    assert codes(is_active="true") == ["EMP-B", "EMP-C"]
    assert codes(department_id=sales["id"], is_active="false") == ["EMP-A"]


def test_employee_code_and_email_are_unique(admin_headers):
    sales = department(admin_headers)
    employee(admin_headers, sales["id"])

    same_code = client.post(f"{API}/employees", json=employee_body(sales["id"], email="other@example.com"), headers=admin_headers)
    same_email = client.post(f"{API}/employees", json=employee_body(sales["id"], "EMP-002", "DANA@example.com"), headers=admin_headers)

    assert (same_code.status_code, same_code.json()["detail"]) == (409, "Employee code already exists")
    assert (same_email.status_code, same_email.json()["detail"]) == (409, "Employee email already exists")


def test_employee_needs_an_existing_active_department(admin_headers):
    missing = client.post(f"{API}/employees", json=employee_body(MISSING_ID), headers=admin_headers)
    assert (missing.status_code, missing.json()["detail"]) == (404, "Department not found")

    closed = department(admin_headers, "Closed", is_active=False)
    inactive = client.post(f"{API}/employees", json=employee_body(closed["id"]), headers=admin_headers)
    assert (inactive.status_code, inactive.json()["detail"]) == (422, "Department is inactive")


def test_employee_can_stay_in_a_department_that_was_deactivated(admin_headers):
    sales = department(admin_headers, "Sales")
    created = employee(admin_headers, sales["id"])
    client.put(f"{API}/departments/{sales['id']}", json={"name": "Sales", "is_active": False}, headers=admin_headers)

    response = client.put(f"{API}/employees/{created['id']}", json=employee_body(sales["id"], job_title="Lead"), headers=admin_headers)
    assert response.status_code == 200


@pytest.mark.parametrize(
    "overrides",
    [
        {"employee_code": "AB"},
        {"email": "not-an-email"},
        {"first_name": ""},
        {"hire_date": "not-a-date"},
        {"phone": "1" * 31},
        {"department_id": "nope"},
    ],
)
def test_invalid_employee_returns_422(admin_headers, overrides):
    sales = department(admin_headers)
    body = {**employee_body(sales["id"]), **overrides}
    assert client.post(f"{API}/employees", json=body, headers=admin_headers).status_code == 422


def test_hire_date_cannot_be_in_the_future(admin_headers):
    sales = department(admin_headers)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    response = client.post(f"{API}/employees", json=employee_body(sales["id"], hire_date=tomorrow), headers=admin_headers)
    assert response.status_code == 422
    assert "Hire date cannot be in the future" in response.text


def test_employee_with_orders_cannot_be_deleted(admin_headers, make_customer, make_product):
    sales = department(admin_headers)
    seller = employee(admin_headers, sales["id"])
    client.post(f"{API}/orders", json=order_body(make_customer(), make_product(), seller["id"]), headers=admin_headers)

    response = client.delete(f"{API}/employees/{seller['id']}", headers=admin_headers)
    assert response.status_code == 409
    assert response.json()["detail"] == "Employee has orders or sales targets and cannot be deleted"


# --------------------------------------------------------------------------- #
# Salesperson on orders
# --------------------------------------------------------------------------- #

def test_order_records_its_salesperson(admin_headers, make_customer, make_product):
    sales = department(admin_headers)
    seller = employee(admin_headers, sales["id"])

    response = client.post(f"{API}/orders", json=order_body(make_customer(), make_product(), seller["id"]), headers=admin_headers)

    assert response.status_code == 201
    assert response.json()["data"]["salesperson_id"] == seller["id"]


def test_order_without_salesperson_still_works(admin_headers, make_customer, make_product):
    response = client.post(f"{API}/orders", json=order_body(make_customer(), make_product()), headers=admin_headers)
    assert response.status_code == 201
    assert response.json()["data"]["salesperson_id"] is None


def test_order_salesperson_must_exist_and_be_active(admin_headers, make_customer, make_product):
    sales = department(admin_headers)
    inactive = employee(admin_headers, sales["id"], is_active=False)
    customer, product = make_customer(), make_product()

    missing = client.post(f"{API}/orders", json=order_body(customer, product, MISSING_ID), headers=admin_headers)
    retired = client.post(f"{API}/orders", json=order_body(customer, product, inactive["id"]), headers=admin_headers)

    assert (missing.status_code, missing.json()["detail"]) == (404, "Salesperson not found")
    assert (retired.status_code, retired.json()["detail"]) == (422, "Salesperson is inactive")


def test_order_update_keeps_salesperson_when_omitted(admin_headers, make_customer, make_product):
    sales = department(admin_headers)
    seller = employee(admin_headers, sales["id"])
    other = employee(admin_headers, sales["id"], "EMP-002", "other@example.com")
    customer, product = make_customer(), make_product()
    order = client.post(f"{API}/orders", json=order_body(customer, product, seller["id"]), headers=admin_headers).json()["data"]

    def put(body):
        response = client.put(f"{API}/orders/{order['id']}", json=body, headers=admin_headers)
        assert response.status_code == 200, response.text
        return response.json()["data"]["salesperson_id"]

    assert put(order_body(customer, product)) == seller["id"]  # older clients: unchanged
    assert put(order_body(customer, product, other["id"])) == other["id"]
    assert put({**order_body(customer, product), "salesperson_id": None}) is None


def test_deactivated_salesperson_can_stay_on_an_order(admin_headers, make_customer, make_product):
    sales = department(admin_headers)
    seller = employee(admin_headers, sales["id"])
    customer, product = make_customer(), make_product()
    order = client.post(f"{API}/orders", json=order_body(customer, product, seller["id"]), headers=admin_headers).json()["data"]
    client.put(f"{API}/employees/{seller['id']}", json=employee_body(sales["id"], is_active=False), headers=admin_headers)

    response = client.put(f"{API}/orders/{order['id']}", json=order_body(customer, product, seller["id"], quantity=2), headers=admin_headers)
    assert response.status_code == 200


# --------------------------------------------------------------------------- #
# Sales targets
# --------------------------------------------------------------------------- #

def target(headers, amount="1000.00", period=None, **owner):
    body = {"target_period": (period or month_start()).isoformat(), "target_amount": amount, **owner}
    return client.post(f"{API}/sales-targets", json=body, headers=headers)


def test_employee_target_progress_counts_their_orders_this_month(admin_headers, make_customer, make_product, db):
    sales = department(admin_headers)
    seller = employee(admin_headers, sales["id"])
    other = employee(admin_headers, sales["id"], "EMP-002", "other@example.com")
    customer, product = make_customer(), make_product(quantity=100)

    def order(salesperson, quantity):
        return client.post(f"{API}/orders", json=order_body(customer, product, salesperson, quantity), headers=admin_headers).json()["data"]

    order(seller["id"], 2)  # 200.00
    order(seller["id"], 1)  # 100.00
    order(other["id"], 5)  # another salesperson
    order(None, 4)  # nobody
    cancelled = order(seller["id"], 3)
    last_month = order(seller["id"], 6)
    db.execute(update(Order).where(Order.id == cancelled["id"]).values(order_status="CANCELLED"))
    db.execute(
        update(Order)
        .where(Order.id == last_month["id"])
        .values(order_date=datetime.combine(month_start() - timedelta(days=1), datetime.min.time(), timezone.utc))
    )
    db.commit()

    response = target(admin_headers, "1000.00", employee_id=seller["id"])

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["employee_name"] == "Dana Seller" and data["department_id"] is None
    assert data["target_period"] == month_start().isoformat()
    assert data["target_amount"] == 1000.0
    assert data["achieved_amount"] == 300.0
    assert data["order_count"] == 2
    assert data["progress_percent"] == 30.0


def test_department_target_counts_orders_of_its_employees(admin_headers, make_customer, make_product):
    sales = department(admin_headers, "Sales")
    support = department(admin_headers, "Support")
    a = employee(admin_headers, sales["id"], "EMP-A", "a@example.com")
    b = employee(admin_headers, sales["id"], "EMP-B", "b@example.com")
    c = employee(admin_headers, support["id"], "EMP-C", "c@example.com")
    customer, product = make_customer(), make_product(quantity=100)
    for seller, quantity in ((a, 1), (b, 2), (c, 4)):
        client.post(f"{API}/orders", json=order_body(customer, product, seller["id"], quantity), headers=admin_headers)

    data = target(admin_headers, "400.00", department_id=sales["id"]).json()["data"]

    assert data["department_name"] == "Sales"
    assert data["achieved_amount"] == 300.0
    assert data["progress_percent"] == 75.0


def test_target_period_is_stored_as_the_month_start(admin_headers):
    sales = department(admin_headers)
    data = target(admin_headers, period=date(2026, 3, 17), department_id=sales["id"]).json()["data"]
    assert data["target_period"] == "2026-03-01"
    assert data["achieved_amount"] == 0 and data["progress_percent"] == 0


def test_one_target_per_owner_and_month(admin_headers):
    sales = department(admin_headers)
    seller = employee(admin_headers, sales["id"])
    target(admin_headers, period=date(2026, 3, 1), employee_id=seller["id"])

    duplicate = target(admin_headers, period=date(2026, 3, 20), employee_id=seller["id"])
    assert (duplicate.status_code, duplicate.json()["detail"]) == (409, "A target already exists for this owner and month")
    # The department and other months are separate owners/periods.
    assert target(admin_headers, period=date(2026, 3, 1), department_id=sales["id"]).status_code == 201
    assert target(admin_headers, period=date(2026, 4, 1), employee_id=seller["id"]).status_code == 201


def test_target_update_list_filter_and_delete(admin_headers):
    sales = department(admin_headers)
    seller = employee(admin_headers, sales["id"])
    march = target(admin_headers, period=date(2026, 3, 1), employee_id=seller["id"]).json()["data"]
    target(admin_headers, period=date(2026, 4, 1), employee_id=seller["id"])
    target(admin_headers, period=date(2026, 3, 1), department_id=sales["id"])

    response = client.put(
        f"{API}/sales-targets/{march['id']}",
        json={"employee_id": seller["id"], "target_period": "2026-03-05", "target_amount": "2500.50"},
        headers=admin_headers,
    )
    assert response.status_code == 200 and response.json()["data"]["target_amount"] == 2500.5

    def periods(**params):
        rows = client.get(f"{API}/sales-targets", params=params, headers=admin_headers).json()["data"]
        return [(r["target_period"], r["employee_id"] is not None) for r in rows]

    assert periods() == [("2026-04-01", True), ("2026-03-01", True), ("2026-03-01", False)]
    assert periods(period="2026-03-31") == [("2026-03-01", True), ("2026-03-01", False)]
    assert periods(employee_id=seller["id"]) == [("2026-04-01", True), ("2026-03-01", True)]
    assert periods(department_id=sales["id"]) == [("2026-03-01", False)]

    assert client.delete(f"{API}/sales-targets/{march['id']}", headers=admin_headers).status_code == 200
    assert client.get(f"{API}/sales-targets/{march['id']}", headers=admin_headers).status_code == 404


def test_employee_with_targets_cannot_be_deleted(admin_headers):
    sales = department(admin_headers)
    seller = employee(admin_headers, sales["id"])
    target(admin_headers, employee_id=seller["id"])
    assert client.delete(f"{API}/employees/{seller['id']}", headers=admin_headers).status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"target_period": "2026-01-01", "target_amount": "10.00"},  # no owner
        {"employee_id": MISSING_ID, "department_id": MISSING_ID, "target_period": "2026-01-01", "target_amount": "10.00"},
        {"department_id": MISSING_ID, "target_period": "2026-01-01", "target_amount": "0"},
        {"department_id": MISSING_ID, "target_period": "2026-01-01", "target_amount": "-5"},
        {"department_id": MISSING_ID, "target_period": "2026-01-01", "target_amount": "1.005"},
        {"department_id": MISSING_ID, "target_period": "January", "target_amount": "10.00"},
    ],
)
def test_invalid_target_returns_422(admin_headers, body):
    assert client.post(f"{API}/sales-targets", json=body, headers=admin_headers).status_code == 422


def test_target_owner_must_exist(admin_headers):
    for owner, detail in (({"employee_id": MISSING_ID}, "Employee not found"), ({"department_id": MISSING_ID}, "Department not found")):
        response = target(admin_headers, **owner)
        assert (response.status_code, response.json()["detail"]) == (404, detail)


def test_missing_records_return_404(admin_headers):
    for resource, detail in (("departments", "Department not found"), ("employees", "Employee not found"), ("sales-targets", "Sales target not found")):
        response = client.get(f"{API}/{resource}/{MISSING_ID}", headers=admin_headers)
        assert (response.status_code, response.json()["detail"]) == (404, detail)


# --------------------------------------------------------------------------- #
# Departments follow the employee access rules
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("role", ALL_ROLES)
def test_department_access_follows_employee_rules(admin_headers, headers_for_role, role):
    rules = RULES["employees"]
    headers = headers_for_role(role)
    existing = department(admin_headers, "Existing")

    assert (client.get(f"{API}/departments", headers=headers).status_code == 200) == (role in rules["list"])
    created = client.post(f"{API}/departments", json={"name": f"New {role}"}, headers=headers)
    assert created.status_code == (201 if role in rules["create"] else 403)
    updated = client.put(f"{API}/departments/{existing['id']}", json={"name": "Renamed"}, headers=headers)
    assert updated.status_code == (200 if role in rules["update"] else 403)
    deleted = client.delete(f"{API}/departments/{existing['id']}", headers=headers)
    assert deleted.status_code == (200 if role in rules["delete"] else 403)


def test_organization_requires_authentication():
    for resource in ("departments", "employees", "sales-targets"):
        assert client.get(f"{API}/{resource}").status_code == 401
