"""Tests for the audit trail (app/services/audit.py) and GET /audit-logs."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.main import app
from app.models.audit import AuditLog
from tests.conftest import TEST_PASSWORD

API = settings.API_V1_PREFIX
client = TestClient(app)
AGENT = {"User-Agent": "audit-tests/1.0"}


def entries(db, **filters) -> list[AuditLog]:
    db.expire_all()
    statement = select(AuditLog).order_by(AuditLog.created_at, AuditLog.action)
    for key, value in filters.items():
        statement = statement.where(getattr(AuditLog, key) == value)
    return list(db.scalars(statement))


def create_category(headers, name="Laptops"):
    response = client.post(f"{API}/categories", json={"name": name}, headers={**headers, **AGENT})
    assert response.status_code == 201, response.text
    return response.json()["data"]


# --------------------------------------------------------------------------- #
# Recording changes
# --------------------------------------------------------------------------- #

def test_create_is_recorded_with_actor_ip_and_user_agent(db, admin):
    category = create_category(admin.headers)

    [entry] = entries(db, resource_type="categories")
    assert entry.action == "CREATE"
    assert str(entry.resource_id) == category["id"]
    assert entry.user_id == admin.id
    assert entry.ip_address == "testclient"
    assert entry.user_agent == "audit-tests/1.0"
    assert entry.old_values is None
    assert entry.new_values["name"] == "Laptops"
    assert entry.new_values["id"] == category["id"]
    assert "created_at" not in entry.new_values


def test_update_records_only_changed_fields(db, admin):
    category = create_category(admin.headers)
    response = client.put(
        f"{API}/categories/{category['id']}",
        json={"name": "Notebooks", "description": None},
        headers=admin.headers,
    )
    assert response.status_code == 200, response.text

    [entry] = entries(db, resource_type="categories", action="UPDATE")
    assert entry.old_values == {"name": "Laptops"}
    assert entry.new_values == {"name": "Notebooks"}
    assert entry.user_id == admin.id


def test_update_without_changes_is_not_recorded(db, admin):
    category = create_category(admin.headers)
    response = client.put(f"{API}/categories/{category['id']}", json={"name": "Laptops"}, headers=admin.headers)
    assert response.status_code == 200, response.text

    assert entries(db, resource_type="categories", action="UPDATE") == []


def test_delete_records_the_previous_values(db, admin):
    category = create_category(admin.headers)
    response = client.delete(f"{API}/categories/{category['id']}", headers=admin.headers)
    assert response.status_code == 200, response.text

    [entry] = entries(db, resource_type="categories", action="DELETE")
    assert str(entry.resource_id) == category["id"]
    assert entry.old_values["name"] == "Laptops"
    assert entry.new_values is None


def test_failed_request_leaves_no_audit_entry(db, admin):
    create_category(admin.headers)
    response = client.post(f"{API}/categories", json={"name": "Laptops"}, headers=admin.headers)
    assert response.status_code == 409

    assert len(entries(db, resource_type="categories")) == 1


def test_money_and_dates_are_stored_as_strings(db, admin, make_customer, make_product):
    customer = make_customer()
    product = make_product(quantity=5)
    response = client.post(
        f"{API}/orders",
        json={
            "customer_id": str(customer.id),
            "items": [{"product_id": str(product.id), "quantity": 2, "unit_price": "12.50"}],
            "shipping_address": "1 Market Street",
            "billing_address": "1 Market Street",
        },
        headers=admin.headers,
    )
    assert response.status_code == 201, response.text

    [entry] = entries(db, resource_type="orders")
    assert entry.new_values["total_amount"] == "25.00"
    assert entry.new_values["customer_id"] == str(customer.id)
    # Order lines and the stock ledger are not audited row by row.
    assert entries(db, resource_type="order_items") == []
    assert entries(db, resource_type="inventory") == []
    assert entries(db, resource_type="inventory_transactions") == []


def test_direct_session_changes_are_not_audited(db, make_customer):
    make_customer()
    assert entries(db) == []


# --------------------------------------------------------------------------- #
# Registration and sign-in
# --------------------------------------------------------------------------- #

def test_registration_is_recorded_without_the_password(db):
    response = client.post(
        f"{API}/auth/register",
        json={"first_name": "Ana", "last_name": "Lee", "email": "ana@example.com", "password": "Str0ng-Passw0rd!"},
    )
    assert response.status_code == 201, response.text

    [entry] = entries(db, resource_type="users")
    assert entry.action == "CREATE"
    assert entry.user_id is None
    assert entry.new_values["email"] == "ana@example.com"
    assert "password_hash" not in entry.new_values
    assert "Str0ng-Passw0rd!" not in str(entry.new_values)


def test_successful_login_is_recorded(db, admin):
    response = client.post(f"{API}/auth/login", json={"email": admin.email, "password": TEST_PASSWORD})
    assert response.status_code == 200, response.text

    [entry] = entries(db, action="LOGIN")
    assert entry.user_id == admin.id
    assert entry.resource_id == admin.id
    assert entry.resource_type == "users"


def test_logout_is_recorded(db, admin):
    response = client.post(f"{API}/auth/logout", headers={**admin.headers, **AGENT})
    assert response.status_code == 200, response.text
    assert response.json()["message"] == "Logged out"

    [entry] = entries(db, action="LOGOUT")
    assert entry.user_id == admin.id
    assert entry.resource_id == admin.id
    assert entry.resource_type == "users"
    assert entry.user_agent == AGENT["User-Agent"]


def test_logout_requires_authentication(db):
    assert client.post(f"{API}/auth/logout").status_code == 401
    assert entries(db, action="LOGOUT") == []


@pytest.mark.parametrize(
    "case, reason, status",
    [("unknown", "unknown email", 401), ("wrong", "wrong password", 401), ("inactive", "inactive account", 403)],
)
def test_failed_logins_are_recorded(db, make_user, case, reason, status):
    user = make_user(is_active=case != "inactive")
    email = "nobody@example.com" if case == "unknown" else user.email
    password = "Wrong-Passw0rd!" if case == "wrong" else TEST_PASSWORD
    response = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert response.status_code == status

    [entry] = entries(db, action="LOGIN_FAILED")
    assert entry.new_values == {"email": email, "reason": reason}
    assert entry.user_id == (None if case == "unknown" else user.id)
    assert password not in str(entry.new_values)
    assert entries(db, action="LOGIN") == []


# --------------------------------------------------------------------------- #
# GET /audit-logs
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("role", ["MANAGER", "SALES", "ANALYST"])
def test_only_admins_can_read_the_audit_log(headers_for_role, role):
    response = client.get(f"{API}/audit-logs", headers=headers_for_role(role))
    assert response.status_code == 403


def test_audit_log_requires_authentication():
    assert client.get(f"{API}/audit-logs").status_code in (401, 403)


def test_list_returns_newest_first_with_user_details(admin):
    category = create_category(admin.headers)
    client.delete(f"{API}/categories/{category['id']}", headers=admin.headers)

    response = client.get(f"{API}/audit-logs", headers=admin.headers)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["total"] == 2
    assert [item["action"] for item in data["items"]] == ["DELETE", "CREATE"]
    first = data["items"][0]
    assert first["user_email"] == admin.email
    assert first["user_name"].startswith("Test ")
    assert first["resource_type"] == "categories"
    assert first["resource_id"] == category["id"]


def test_list_filters_and_pages(admin):
    for name in ("Alpha", "Beta", "Gamma"):
        create_category(admin.headers, name)
    create_category(admin.headers, "Delta")
    category_id = client.get(f"{API}/categories", headers=admin.headers).json()["data"][0]["id"]

    by_resource = client.get(f"{API}/audit-logs", params={"resource_id": category_id}, headers=admin.headers)
    assert by_resource.json()["data"]["total"] == 1

    page = client.get(
        f"{API}/audit-logs",
        params={"resource_type": "categories", "action": "CREATE", "limit": 2, "offset": 2},
        headers=admin.headers,
    ).json()["data"]
    assert page["total"] == 4
    assert len(page["items"]) == 2
    assert (page["limit"], page["offset"]) == (2, 2)

    by_user = client.get(f"{API}/audit-logs", params={"user_id": str(admin.id)}, headers=admin.headers)
    assert by_user.json()["data"]["total"] == 4

    none_yet = client.get(f"{API}/audit-logs", params={"action": "DELETE"}, headers=admin.headers)
    assert none_yet.json()["data"] == {"items": [], "total": 0, "limit": 100, "offset": 0}


@pytest.mark.parametrize(
    "params",
    [
        {"action": "EXPLODE"},
        {"resource_type": "role_permissions"},
        {"limit": 0},
        {"limit": 501},
        {"offset": -1},
        {"resource_id": "not-a-uuid"},
        {"created_from": "2026-02-01T00:00:00Z", "created_to": "2026-01-01T00:00:00Z"},
    ],
)
def test_invalid_filters_return_422(admin, params):
    response = client.get(f"{API}/audit-logs", params=params, headers=admin.headers)
    assert response.status_code == 422, response.text


def test_date_range_filter(admin):
    create_category(admin.headers)
    future = client.get(
        f"{API}/audit-logs", params={"created_from": "2999-01-01T00:00:00Z"}, headers=admin.headers
    ).json()["data"]
    past = client.get(
        f"{API}/audit-logs", params={"created_to": "2999-01-01T00:00:00Z"}, headers=admin.headers
    ).json()["data"]
    assert future["total"] == 0
    assert past["total"] == 1
