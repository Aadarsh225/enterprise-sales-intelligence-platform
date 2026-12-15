"""Error handling and reliability tests for the whole backend.

Covers:
- The custom NexaSalesException handler registered in app/main.py.
- Framework-level errors: unknown routes, wrong methods, malformed bodies.
- Unhandled exceptions in production mode (debug off) do not leak details.
- A single cross-API table of the 404 / 409 / 422 / 401 / 403 contract.
- Route registration and OpenAPI integrity (unique operation IDs, Bearer
  security on every protected route).
- Application lifespan (startup / shutdown hooks).

Data lives in the PostgreSQL test database (see conftest.py), which is emptied
before every test. Temporary test-only routes are added to the real app inside fixtures and are
always removed afterwards.
"""
import logging
import uuid
import warnings
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.api import customers as customers_module
from app.api import orders as orders_module
from app.api import products as products_module
from app.core.config import settings
from app.core.exceptions import (
    ForbiddenException,
    NexaSalesException,
    ResourceNotFoundException,
    UnauthorizedException,
)
from app.main import app
from app.models import Customer, Order, Product, User


API = settings.API_V1_PREFIX
TEST_ROUTE_PREFIX = "/__test_errors__"

FORBIDDEN_DETAIL = "You do not have permission to access this resource"
INVALID_TOKEN_DETAIL = "Invalid or expired authentication token"
MISSING_ID = "00000000-0000-4000-8000-000000000999"  # a valid UUID that is never stored


client = TestClient(app)


# --------------------------------------------------------------------------- #
# Fixtures and helpers
# --------------------------------------------------------------------------- #

@pytest.fixture
def temporary_routes(monkeypatch):
    """Register test-only routes that raise errors, then remove them again."""
    added = []

    def add(path: str, endpoint) -> None:
        app.add_api_route(f"{TEST_ROUTE_PREFIX}{path}", endpoint, methods=["GET"])
        added.append(app.router.routes[-1])

    monkeypatch.setattr(app, "openapi_schema", None)
    yield add
    for route in added:
        app.router.routes.remove(route)


def row_counts(db) -> dict[str, int]:
    db.expire_all()
    return {
        model.__tablename__: db.scalar(select(func.count()).select_from(model))
        for model in (Customer, Product, Order, User)
    }


def customer_payload(code: str = "CUST-001") -> dict:
    return {"customer_code": code, "customer_type": "BUSINESS", "company_name": "Acme"}


def product_payload(code: str = "PRD-001") -> dict:
    return {
        "product_code": code,
        "name": "Label Printer",
        "unit_price": 25.0,
        "cost_price": 15.0,
        "quantity_on_hand": 3,
    }


def order_payload(customer_id: str = MISSING_ID, product_id: str = MISSING_ID) -> dict:
    return {
        "customer_id": customer_id,
        "items": [{"product_id": product_id, "quantity": 1, "unit_price": 25.0}],
        "shipping_address": "1 Market Street",
        "billing_address": "1 Market Street",
    }


# --------------------------------------------------------------------------- #
# 1. Custom NexaSalesException handler
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    ("exception", "expected_status", "expected_message"),
    [
        pytest.param(NexaSalesException("Generic business rule failed"), 400,
                     "Generic business rule failed", id="base-default-400"),
        pytest.param(NexaSalesException("Teapot", status_code=418), 418, "Teapot", id="base-custom-status"),
        pytest.param(ResourceNotFoundException(), 404, "Resource not found", id="not-found-default"),
        pytest.param(ResourceNotFoundException("Invoice not found"), 404, "Invoice not found", id="not-found-custom"),
        pytest.param(UnauthorizedException(), 401, "Unauthorized access", id="unauthorized-default"),
        pytest.param(ForbiddenException(), 403, "Permission denied", id="forbidden-default"),
        pytest.param(ForbiddenException("Managers only"), 403, "Managers only", id="forbidden-custom"),
    ],
)
def test_custom_exception_handler_returns_standard_error_envelope(
    temporary_routes, exception, expected_status, expected_message
):
    def endpoint():
        raise exception

    temporary_routes("/custom", endpoint)

    response = client.get(f"{TEST_ROUTE_PREFIX}/custom")

    assert response.status_code == expected_status
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"success": False, "message": expected_message, "data": None}


def test_custom_exception_handler_logs_the_error(temporary_routes, caplog):
    def endpoint():
        raise ResourceNotFoundException("Report 42 not found")

    temporary_routes("/logged", endpoint)

    with caplog.at_level(logging.ERROR, logger="nexasales"):
        client.get(f"{TEST_ROUTE_PREFIX}/logged")

    assert "Application error: Report 42 not found" in caplog.text


def test_custom_exception_handler_works_for_async_endpoints(temporary_routes):
    async def endpoint():
        raise UnauthorizedException("Session expired")

    temporary_routes("/async", endpoint)

    response = client.get(f"{TEST_ROUTE_PREFIX}/async")

    assert response.status_code == 401
    assert response.json()["message"] == "Session expired"


@pytest.mark.parametrize(
    ("exc_class", "status_code", "default_message"),
    [
        (ResourceNotFoundException, 404, "Resource not found"),
        (UnauthorizedException, 401, "Unauthorized access"),
        (ForbiddenException, 403, "Permission denied"),
    ],
)
def test_exception_classes_defaults(exc_class, status_code, default_message):
    exc = exc_class()

    assert isinstance(exc, NexaSalesException)
    assert exc.status_code == status_code
    assert exc.message == default_message
    assert str(exc) == default_message


def test_temporary_routes_are_removed_after_use():
    paths = {getattr(route, "path", "") for route in app.router.routes}

    assert not any(path.startswith(TEST_ROUTE_PREFIX) for path in paths)


# --------------------------------------------------------------------------- #
# 2. Unhandled exceptions must not leak internals in production mode
# --------------------------------------------------------------------------- #

def test_unhandled_exception_returns_generic_500_when_debug_is_off(temporary_routes, monkeypatch):
    def endpoint():
        raise RuntimeError("database password is hunter2")

    temporary_routes("/crash", endpoint)
    # Simulate production: debug off. The middleware stack is cached, so it is
    # cleared to be rebuilt; monkeypatch restores both attributes afterwards.
    monkeypatch.setattr(app, "debug", False)
    monkeypatch.setattr(app, "middleware_stack", None)
    production_client = TestClient(app, raise_server_exceptions=False)

    response = production_client.get(f"{TEST_ROUTE_PREFIX}/crash")

    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert "hunter2" not in response.text
    assert "Traceback" not in response.text


# --------------------------------------------------------------------------- #
# 3. Framework-level errors: routing, methods and malformed requests
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "path",
    ["/does-not-exist", f"{API}/does-not-exist", f"{API}/customers/{MISSING_ID}/extra", "/api/v2/customers"],
)
def test_unknown_routes_return_404(admin_headers, path):
    response = client.get(path, headers=admin_headers)

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


@pytest.mark.parametrize(
    ("method", "path", "allowed"),
    [
        ("PATCH", f"{API}/customers", {"GET", "POST"}),
        ("DELETE", f"{API}/products", {"GET", "POST"}),
        ("PATCH", f"{API}/orders/{MISSING_ID}", {"GET", "PUT", "DELETE"}),
        ("POST", f"{API}/health", {"GET"}),
        ("GET", f"{API}/auth/login", {"POST"}),
        ("PUT", f"{API}/auth/me", {"GET"}),
    ],
)
def test_wrong_http_method_returns_405_with_allow_header(admin_headers, method, path, allowed):
    response = client.request(method, path, headers=admin_headers)

    assert response.status_code == 405
    assert response.json() == {"detail": "Method Not Allowed"}
    # FastAPI registers one route per method, so Starlette's Allow header only
    # lists the methods of the first matching route, not every method on the path.
    advertised = {m.strip() for m in response.headers["allow"].split(",")}
    assert advertised and advertised <= allowed
    assert method not in advertised


JSON_BODY_ENDPOINTS = [
    pytest.param("POST", f"{API}/customers", id="create-customer"),
    pytest.param("POST", f"{API}/products", id="create-product"),
    pytest.param("POST", f"{API}/orders", id="create-order"),
    pytest.param("POST", f"{API}/auth/register", id="register"),
    pytest.param("POST", f"{API}/auth/login", id="login"),
    pytest.param("POST", f"{API}/auth/refresh", id="refresh"),
]


@pytest.mark.parametrize(("method", "path"), JSON_BODY_ENDPOINTS)
def test_malformed_json_returns_422(admin_headers, method, path):
    response = client.request(
        method, path, content=b'{"broken": ', headers={**admin_headers, "Content-Type": "application/json"}
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "json_invalid"


@pytest.mark.parametrize(
    ("body", "content_type"),
    [
        pytest.param(None, None, id="missing-body"),
        pytest.param(b"[]", "application/json", id="json-array"),
        pytest.param(b'"text"', "application/json", id="json-string"),
        pytest.param(b"null", "application/json", id="json-null"),
        pytest.param(b"customer_code=CUST-001", "application/x-www-form-urlencoded", id="form-encoded"),
    ],
)
@pytest.mark.parametrize(("method", "path"), JSON_BODY_ENDPOINTS)
def test_wrong_body_shape_returns_422(admin_headers, method, path, body, content_type):
    headers = dict(admin_headers)
    if content_type:
        headers["Content-Type"] = content_type

    response = client.request(method, path, content=body, headers=headers)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_validation_error_response_identifies_the_bad_field(admin_headers):
    response = client.post(
        f"{API}/products", json={**product_payload(), "unit_price": -1}, headers=admin_headers
    )

    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", "unit_price"]
    assert error["type"] == "greater_than"


@pytest.mark.parametrize("resource", ["customers", "products", "orders"])
@pytest.mark.parametrize(
    "bad_id",
    ["abc", "1.5", "-", "1e3", "1", "0", "-1", "9" * 40, "00000000-0000-0000-0000-00000000000g"],
)
def test_non_uuid_path_ids_return_422(admin_headers, resource, bad_id):
    # IDs are UUIDs: integers (the old ID format) are now rejected before any lookup.
    response = client.get(f"{API}/{resource}/{bad_id}", headers=admin_headers)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", f"{resource[:-1]}_id"]


@pytest.mark.parametrize("resource", ["customers", "products", "orders"])
@pytest.mark.parametrize(
    "edge_id",
    ["00000000-0000-0000-0000-000000000000", "ffffffff-ffff-ffff-ffff-ffffffffffff", MISSING_ID.upper()],
)
def test_edge_case_uuid_ids_return_404_not_500(admin_headers, resource, edge_id):
    response = client.get(f"{API}/{resource}/{edge_id}", headers=admin_headers)

    assert response.status_code == 404


def test_failed_requests_do_not_change_state(admin_headers, no_role_headers, db):
    before = row_counts(db)

    client.post(f"{API}/customers", content=b"{oops", headers={**admin_headers, "Content-Type": "application/json"})
    client.post(f"{API}/products", json={"product_code": "X"}, headers=admin_headers)
    client.post(f"{API}/orders", json=order_payload(), headers=no_role_headers)
    client.post(f"{API}/orders", json=order_payload(), headers=admin_headers)  # unknown customer -> 404
    client.post(f"{API}/customers", json=customer_payload())

    assert row_counts(db) == before


# --------------------------------------------------------------------------- #
# 4. Cross-API error contract: 404, 409, 422, 401, 403
# --------------------------------------------------------------------------- #

def _expired_token(user_id) -> dict[str, str]:
    token = jwt.encode(
        {"sub": str(user_id), "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    return {"Authorization": f"Bearer {token}"}


def _seed(admin_headers) -> dict[str, str]:
    """Create one of everything through the API, as ADMIN; returns the new IDs."""
    customer = client.post(f"{API}/customers", json=customer_payload(), headers=admin_headers)
    product = client.post(f"{API}/products", json=product_payload(), headers=admin_headers)
    assert (customer.status_code, product.status_code) == (201, 201)
    ids = {"customer": customer.json()["data"]["id"], "product": product.json()["data"]["id"]}
    order = client.post(f"{API}/orders", json=order_payload(ids["customer"], ids["product"]), headers=admin_headers)
    assert order.status_code == 201
    ids["order"] = order.json()["data"]["id"]
    assert client.post(
        f"{API}/auth/register",
        json={"first_name": "Test", "last_name": "User", "email": "dup@example.com",
              "password": "Test-Only-Passw0rd!"},
    ).status_code == 201
    return ids


ERROR_CONTRACT = [
    # --- 404: nonexistent resources
    ("GET", f"/customers/{MISSING_ID}", None, "admin", 404, "Customer not found"),
    ("PUT", f"/customers/{MISSING_ID}", customer_payload("CUST-999"), "admin", 404, "Customer not found"),
    ("DELETE", f"/customers/{MISSING_ID}", None, "admin", 404, "Customer not found"),
    ("GET", f"/products/{MISSING_ID}", None, "admin", 404, "Product not found"),
    ("PUT", f"/products/{MISSING_ID}", product_payload("PRD-999"), "admin", 404, "Product not found"),
    ("DELETE", f"/products/{MISSING_ID}", None, "admin", 404, "Product not found"),
    ("GET", f"/orders/{MISSING_ID}", None, "admin", 404, "Order not found"),
    ("PUT", f"/orders/{MISSING_ID}", "valid-order", "admin", 404, "Order not found"),
    ("DELETE", f"/orders/{MISSING_ID}", None, "admin", 404, "Order not found"),
    # --- 409: duplicates, where the API enforces uniqueness
    ("POST", "/customers", customer_payload("CUST-001"), "admin", 409, "Customer code already exists"),
    ("POST", "/products", product_payload("PRD-001"), "admin", 409, "Product code already exists"),
    ("POST", "/auth/register",
     {"first_name": "Other", "last_name": "Person", "email": "dup@example.com", "password": "Another-Passw0rd!"},
     "none", 409, "Email is already registered"),
    # --- 422: validation failures
    ("POST", "/customers", {**customer_payload("CUST-002"), "customer_type": "ALIEN"}, "admin", 422, None),
    ("POST", "/products", {**product_payload("PRD-002"), "quantity_on_hand": -1}, "admin", 422, None),
    ("POST", "/orders", {**order_payload(), "items": []}, "admin", 422, None),
    ("POST", "/orders", order_payload(customer_id=1, product_id=1), "admin", 422, None),
    ("POST", "/auth/register", {"email": "x@example.com"}, "none", 422, None),
    ("POST", "/auth/login", {"email": "not-an-email", "password": "whatever123"}, "none", 422, None),
    # --- 401: authentication failures
    ("GET", "/customers", None, "none", 401, "Not authenticated"),
    ("GET", "/products", None, "expired", 401, INVALID_TOKEN_DETAIL),
    ("GET", "/orders", None, "garbage", 401, INVALID_TOKEN_DETAIL),
    ("GET", "/auth/me", None, "none", 401, "Not authenticated"),
    ("POST", "/auth/login", {"email": "dup@example.com", "password": "Wrong-Passw0rd!"}, "none", 401,
     "Invalid email or password"),
    # --- 403: authorization failures
    ("GET", "/customers", None, "no_role", 403, FORBIDDEN_DETAIL),
    ("POST", "/products", product_payload("PRD-003"), "no_role", 403, FORBIDDEN_DETAIL),
    ("DELETE", "/orders/{order}", None, "no_role", 403, FORBIDDEN_DETAIL),
    ("DELETE", "/customers/{customer}", None, "admin", 409, "Customer has existing orders and cannot be deleted"),
    ("DELETE", "/products/{product}", None, "admin", 409,
     "Product is used in existing orders and cannot be deleted"),
    ("POST", "/orders", "unknown-customer-order", "admin", 404, "Customer not found"),
]


@pytest.mark.parametrize(
    ("method", "path", "body", "auth", "status", "detail"),
    [pytest.param(*case, id=f"{case[4]}-{case[0]}-{case[1]}-{case[3]}") for case in ERROR_CONTRACT],
)
def test_error_contract_across_apis(admin, admin_headers, no_role_headers, method, path, body, auth, status, detail):
    ids = _seed(admin_headers)
    headers = {
        "admin": admin_headers,
        "no_role": no_role_headers,
        "none": {},
        "expired": _expired_token(admin.id),
        "garbage": {"Authorization": "Bearer not-a-jwt"},
    }[auth]
    if body == "valid-order":
        body = order_payload(ids["customer"], ids["product"])
    elif body == "unknown-customer-order":
        body = order_payload(MISSING_ID, ids["product"])

    response = client.request(method, f"{API}{path.format(**ids)}", json=body, headers=headers)

    assert response.status_code == status, response.text
    if detail is not None:
        assert response.json()["detail"] == detail
    if status == 401 and auth != "none" and path != "/auth/login":
        assert response.headers["www-authenticate"] == "Bearer"


def test_authentication_is_checked_before_authorization_and_validation():
    # No token + invalid body + forbidden action: authentication fails first.
    response = client.post(f"{API}/products", json={"product_code": "X"})

    assert response.status_code == 401


def test_authorization_is_checked_before_resource_lookup(no_role_headers):
    # A no-role user must not learn whether a record exists.
    assert client.get(f"{API}/orders/{MISSING_ID}", headers=no_role_headers).status_code == 403
    assert client.delete(f"{API}/customers/{MISSING_ID}", headers=no_role_headers).status_code == 403


# --------------------------------------------------------------------------- #
# 5. Route registration and OpenAPI integrity
# --------------------------------------------------------------------------- #

PUBLIC_OPERATIONS = {
    ("get", "/"),
    ("get", f"{API}/health"),
    ("get", f"{API}/health/database"),
    ("post", f"{API}/auth/register"),
    ("post", f"{API}/auth/login"),
    ("post", f"{API}/auth/refresh"),
}

EXPECTED_OPERATIONS = PUBLIC_OPERATIONS | {("get", f"{API}/auth/me"), ("post", f"{API}/auth/logout")} | {
    (method, path)
    for resource, item in (
        ("customers", "customer_id"),
        ("products", "product_id"),
        ("orders", "order_id"),
        ("categories", "category_id"),
        ("suppliers", "supplier_id"),
        ("payments", "payment_id"),
        ("departments", "department_id"),
        ("employees", "employee_id"),
        ("sales-targets", "target_id"),
    )
    for method, path in (
        ("get", f"{API}/{resource}"),
        ("post", f"{API}/{resource}"),
        ("get", f"{API}/{resource}/{{{item}}}"),
        ("put", f"{API}/{resource}/{{{item}}}"),
        ("delete", f"{API}/{resource}/{{{item}}}"),
    )
} | {
    # Inventory (Day 15): stock levels, reorder levels and the movement ledger.
    ("get", f"{API}/inventory"),
    ("get", f"{API}/inventory/{{product_id}}"),
    ("put", f"{API}/inventory/{{product_id}}/reorder-level"),
    ("get", f"{API}/inventory/movements"),
    ("post", f"{API}/inventory/movements"),
    # Audit log (Day 17): read-only, administrators only.
    ("get", f"{API}/audit-logs"),
    # Customer addresses and purchase history (Day 18).
    ("get", f"{API}/customers/{{customer_id}}/addresses"),
    ("post", f"{API}/customers/{{customer_id}}/addresses"),
    ("put", f"{API}/customers/{{customer_id}}/addresses/{{address_id}}"),
    ("delete", f"{API}/customers/{{customer_id}}/addresses/{{address_id}}"),
    ("get", f"{API}/customers/{{customer_id}}/purchase-history"),
    # CSV imports (Day 19).
    ("get", f"{API}/imports"),
    ("get", f"{API}/imports/{{import_id}}"),
    ("get", f"{API}/imports/templates/{{resource}}"),
    ("post", f"{API}/imports/{{resource}}"),
    ("get", f"{API}/data-quality"),
    # Sales analytics and RFM segmentation (Day 20).
    ("get", f"{API}/analytics/summary"),
    ("get", f"{API}/analytics/trend"),
    ("get", f"{API}/analytics/status"),
    ("get", f"{API}/analytics/top-products"),
    ("get", f"{API}/analytics/top-customers"),
    ("get", f"{API}/analytics/categories"),
    ("get", f"{API}/analytics/salespeople"),
    ("get", f"{API}/analytics/rfm"),
    ("get", f"{API}/analytics/rfm/segments"),
    ("get", f"{API}/analytics/clusters"),
    ("get", f"{API}/analytics/clusters/customers"),
    ("get", f"{API}/analytics/regions"),
    ("get", f"{API}/analytics/cohorts"),
    ("get", f"{API}/analytics/inventory-turnover"),
    # Predictive insights (Day 21).
    ("get", f"{API}/insights/forecast"),
    ("get", f"{API}/insights/churn"),
    ("get", f"{API}/insights/churn/summary"),
    ("get", f"{API}/insights/anomalies/days"),
    ("get", f"{API}/insights/anomalies/orders"),
    # Monitoring (Day 25).
    ("get", f"{API}/monitoring/metrics"),
    # User management (Day 29).
    ("get", f"{API}/users"),
    ("get", f"{API}/users/roles"),
    ("get", f"{API}/users/{{user_id}}"),
    ("put", f"{API}/users/{{user_id}}/roles"),
    ("put", f"{API}/users/{{user_id}}/status"),
}


@pytest.fixture
def openapi_spec(monkeypatch):
    monkeypatch.setattr(app, "openapi_schema", None)
    return app.openapi()


def _operations(spec: dict) -> dict[tuple[str, str], dict]:
    return {
        (method, path): operation
        for path, methods in spec["paths"].items()
        for method, operation in methods.items()
    }


def test_openapi_lists_exactly_the_expected_operations(openapi_spec):
    assert set(_operations(openapi_spec)) == EXPECTED_OPERATIONS


def test_openapi_operation_ids_are_unique(openapi_spec):
    operation_ids = [op["operationId"] for op in _operations(openapi_spec).values()]

    assert len(operation_ids) == len(set(operation_ids))


def test_openapi_generation_emits_no_duplicate_operation_id_warning(monkeypatch):
    monkeypatch.setattr(app, "openapi_schema", None)

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        app.openapi()

    messages = [str(w.message) for w in record]
    assert not any("Duplicate Operation ID" in m for m in messages)


def test_every_protected_operation_requires_bearer_auth(openapi_spec):
    schemes = openapi_spec["components"]["securitySchemes"]
    bearer_schemes = {name for name, s in schemes.items() if s.get("scheme", "").lower() == "bearer"}

    for key, operation in _operations(openapi_spec).items():
        required = {name for requirement in operation.get("security", []) for name in requirement}
        if key in PUBLIC_OPERATIONS:
            assert not required, f"{key} should be public"
        else:
            assert required & bearer_schemes, f"{key} is missing Bearer security"


def _included_routers(routes) -> list:
    """Every APIRouter reachable from the app, following included routers."""
    found = []
    for route in routes:
        router = getattr(route, "original_router", None)
        if router is not None:
            found.append(router)
            found.extend(_included_routers(router.routes))
    return found


@pytest.mark.parametrize(
    ("prefix", "module"),
    [("/customers", customers_module), ("/products", products_module), ("/orders", orders_module)],
)
def test_each_resource_router_has_its_own_prefix_and_handlers(prefix, module):
    # Regression guard: customers.py was once overwritten with a copy of the
    # Product API, registering /products twice and hiding the Customer API.
    assert module.router.prefix == prefix
    assert {route.endpoint.__module__ for route in module.router.routes} == {module.__name__}
    assert module.router in _included_routers(app.router.routes)


def test_no_two_included_routers_share_a_prefix():
    prefixes = [r.prefix for r in _included_routers(app.router.routes) if r.prefix]

    assert len(prefixes) == len(set(prefixes)), prefixes


# --------------------------------------------------------------------------- #
# 6. Application lifespan
# --------------------------------------------------------------------------- #

def test_lifespan_logs_startup_and_shutdown(caplog):
    with caplog.at_level(logging.INFO, logger="nexasales"):
        with TestClient(app) as lifespan_client:
            assert "NexaSales API started successfully" in caplog.text
            assert lifespan_client.get(f"{API}/health").status_code == 200
        assert "NexaSales API shutting down" in caplog.text


def test_lifespan_reports_database_status_without_password(caplog):
    with caplog.at_level(logging.INFO, logger="nexasales"):
        with TestClient(app):
            pass

    assert "Database connection OK" in caplog.text
    password = settings.database_url.password
    if password:
        assert password not in caplog.text
