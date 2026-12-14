"""Day 29: user management API (ADMIN only) and its audit trail."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models.audit import AuditLog
from app.models.identity import Role, User, UserRole

API = "/api/v1"
client = TestClient(app)


def roles_of(db, user_id) -> list[str]:
    db.expire_all()
    return sorted(db.scalars(select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user_id)))


def events(db, user_id, action) -> list[dict]:
    db.expire_all()
    return [
        row.new_values
        for row in db.scalars(
            select(AuditLog).where(AuditLog.resource_id == user_id, AuditLog.action == action).order_by(AuditLog.created_at)
        )
    ]


# --------------------------------------------------------------------------- #
# Access
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("role", ["MANAGER", "SALES", "ANALYST"])
def test_only_admins_can_manage_users(headers_for_role, make_user, role):
    headers = headers_for_role(role)
    target = make_user("SALES")

    assert client.get(f"{API}/users", headers=headers).status_code == 403
    assert client.get(f"{API}/users/roles", headers=headers).status_code == 403
    assert client.put(f"{API}/users/{target.id}/roles", json={"roles": ["ADMIN"]}, headers=headers).status_code == 403
    assert client.put(f"{API}/users/{target.id}/status", json={"is_active": False}, headers=headers).status_code == 403


def test_anonymous_and_role_less_users_are_refused(make_user, no_role_headers):
    assert client.get(f"{API}/users").status_code == 401
    assert client.get(f"{API}/users", headers=no_role_headers).status_code == 403


# --------------------------------------------------------------------------- #
# Listing
# --------------------------------------------------------------------------- #

def test_list_users_with_roles_and_no_password_data(admin, make_user):
    target = make_user("SALES", "ANALYST")

    body = client.get(f"{API}/users", headers=admin.headers).json()

    assert body["success"] is True
    entry = next(u for u in body["data"] if u["id"] == str(target.id))
    assert entry["roles"] == ["ANALYST", "SALES"]
    assert entry["email"] == target.email and entry["is_active"] is True
    assert "password" not in str(body).lower()


def test_list_users_filters_and_paging(admin, make_user):
    sales = make_user("SALES", email="filter.sales@example.com")
    nobody = make_user(email="filter.nobody@example.com")
    inactive = make_user("ANALYST", email="filter.inactive@example.com", is_active=False)
    h = admin.headers

    ids = lambda q: {u["id"] for u in client.get(f"{API}/users?{q}", headers=h).json()["data"]}
    assert str(sales.id) in ids("role=sales") and str(nobody.id) not in ids("role=SALES")
    assert str(nobody.id) in ids("role=NONE") and str(sales.id) not in ids("role=NONE")
    assert ids("is_active=false") >= {str(inactive.id)} and str(sales.id) not in ids("is_active=false")
    assert ids("search=filter.nob") == {str(nobody.id)}

    page = client.get(f"{API}/users?limit=2&offset=0", headers=h).json()["data"]
    assert len(page["items"]) == 2 and page["total"] >= 4


def test_roles_catalogue(admin):
    data = client.get(f"{API}/users/roles", headers=admin.headers).json()["data"]

    assert [r["name"] for r in data] == ["ADMIN", "ANALYST", "MANAGER", "SALES"]
    assert all(r["description"] for r in data)


def test_get_one_user_and_404(admin, make_user):
    target = make_user("MANAGER")

    assert client.get(f"{API}/users/{target.id}", headers=admin.headers).json()["data"]["roles"] == ["MANAGER"]
    assert client.get(f"{API}/users/00000000-0000-4000-8000-000000000999", headers=admin.headers).status_code == 404


# --------------------------------------------------------------------------- #
# Roles
# --------------------------------------------------------------------------- #

def test_replace_roles_and_audit_each_change(db, admin, make_user):
    target = make_user("SALES")

    response = client.put(f"{API}/users/{target.id}/roles", json={"roles": ["analyst", "MANAGER"]}, headers=admin.headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["roles"] == ["ANALYST", "MANAGER"]
    assert data["assigned"] == ["ANALYST", "MANAGER"] and data["revoked"] == ["SALES"]
    assert roles_of(db, target.id) == ["ANALYST", "MANAGER"]
    assigned = events(db, target.id, "ROLE_ASSIGNED")
    assert {e["role"] for e in assigned} == {"ANALYST", "MANAGER"}
    assert all(e["email"] == target.email and e["via"] == "api" for e in assigned)
    assert [e["role"] for e in events(db, target.id, "ROLE_REVOKED")] == ["SALES"]
    actor = db.scalar(select(AuditLog.user_id).where(AuditLog.resource_id == target.id, AuditLog.action == "ROLE_REVOKED"))
    assert actor == admin.id


def test_unchanged_roles_write_nothing(db, admin, make_user):
    target = make_user("SALES")

    response = client.put(f"{API}/users/{target.id}/roles", json={"roles": ["SALES"]}, headers=admin.headers)

    assert response.json()["message"] == "Roles unchanged"
    assert events(db, target.id, "ROLE_ASSIGNED") == [] and events(db, target.id, "ROLE_REVOKED") == []


def test_unknown_role_is_rejected_without_changes(db, admin, make_user):
    target = make_user("SALES")

    response = client.put(f"{API}/users/{target.id}/roles", json={"roles": ["SALES", "OWNER"]}, headers=admin.headers)

    assert response.status_code == 422
    assert "OWNER" in response.json()["detail"]
    assert roles_of(db, target.id) == ["SALES"]


def test_role_changes_take_effect_immediately(admin, make_user):
    target = make_user()
    assert client.get(f"{API}/customers", headers=target.headers).status_code == 403

    client.put(f"{API}/users/{target.id}/roles", json={"roles": ["ANALYST"]}, headers=admin.headers)

    assert client.get(f"{API}/customers", headers=target.headers).status_code == 200


def test_admin_cannot_remove_own_admin_role(db, admin, make_user):
    make_user("ADMIN")  # another admin exists, so only the self-rule applies

    response = client.put(f"{API}/users/{admin.id}/roles", json={"roles": ["SALES"]}, headers=admin.headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "You cannot remove your own ADMIN role"
    assert roles_of(db, admin.id) == ["ADMIN"]


def test_last_active_admin_keeps_the_admin_role(db, admin):
    # Only via the shared service can someone else target the last admin;
    # here the only other admin is inactive, so the rule must hold.
    from app.services import user_admin

    other = db.scalar(select(User).where(User.id == admin.id))
    with pytest.raises(Exception) as caught:
        user_admin.set_roles(db, other, [], actor_id=None, via="cli")
    db.rollback()
    assert getattr(caught.value, "status_code", None) == 409
    assert "last active administrator" in caught.value.detail


def test_another_admin_can_be_demoted_while_one_remains(db, admin, make_user):
    second = make_user("ADMIN")

    response = client.put(f"{API}/users/{second.id}/roles", json={"roles": []}, headers=admin.headers)

    assert response.status_code == 200 and response.json()["data"]["roles"] == []


# --------------------------------------------------------------------------- #
# Status
# --------------------------------------------------------------------------- #

def test_deactivate_and_reactivate(db, admin, make_user):
    target = make_user("SALES")

    off = client.put(f"{API}/users/{target.id}/status", json={"is_active": False}, headers=admin.headers)
    assert off.status_code == 200 and off.json()["message"] == "User deactivated"
    assert client.get(f"{API}/customers", headers=target.headers).status_code == 403  # inactive account

    again = client.put(f"{API}/users/{target.id}/status", json={"is_active": False}, headers=admin.headers)
    assert again.json()["message"] == "User already deactivated"

    on = client.put(f"{API}/users/{target.id}/status", json={"is_active": True}, headers=admin.headers)
    assert on.json()["data"]["is_active"] is True
    updates = events(db, target.id, "UPDATE")
    assert [u["is_active"] for u in updates] == [False, True]


def test_admin_cannot_deactivate_themselves(admin):
    response = client.put(f"{API}/users/{admin.id}/status", json={"is_active": False}, headers=admin.headers)

    assert response.status_code == 409
    assert response.json()["detail"] == "You cannot deactivate your own account"


def test_last_active_admin_cannot_be_deactivated(db, admin, make_user):
    from app.services import user_admin

    with pytest.raises(Exception) as caught:
        user_admin.set_active(db, db.get(User, admin.id), False, actor_id=None)
    db.rollback()
    assert getattr(caught.value, "status_code", None) == 409


def test_status_body_is_validated(admin, make_user):
    target = make_user("SALES")

    assert client.put(f"{API}/users/{target.id}/status", json={}, headers=admin.headers).status_code == 422
    assert client.put(f"{API}/users/{target.id}/roles", json={"roles": "SALES"}, headers=admin.headers).status_code == 422
