"""`python -m app.cli set-password`: reset a password from the server."""
import pytest
from fastapi.testclient import TestClient

from app import cli
from app.core.security import verify_password
from app.main import app
from app.models.identity import User
from tests.conftest import TEST_PASSWORD

API = "/api/v1"
NEW_PASSWORD = "Fresh-Passw0rd-2026"

client = TestClient(app)


def login(email: str, password: str) -> int:
    return client.post(f"{API}/auth/login", json={"email": email, "password": password}).status_code


@pytest.fixture
def prompts(monkeypatch):
    """Answer getpass prompts in order, and record what was asked."""
    asked = []

    def answer(*replies):
        queue = list(replies)

        def fake_getpass(prompt=""):
            asked.append(prompt)
            return queue.pop(0)

        monkeypatch.setattr(cli.getpass, "getpass", fake_getpass)
        return asked

    return answer


def test_set_password_changes_the_hash(db, make_user):
    user = make_user("ADMIN")

    message = cli.set_password(db, user.email, NEW_PASSWORD)

    assert message == f"Password updated for {user.email}."
    db.expire_all()
    stored = db.get(User, user.id).password_hash
    assert stored.startswith("$argon2") and NEW_PASSWORD not in stored
    assert verify_password(NEW_PASSWORD, stored)


def test_command_resets_the_password_end_to_end(make_user, prompts, capsys):
    user = make_user("ADMIN")
    asked = prompts(NEW_PASSWORD, NEW_PASSWORD)

    assert cli.main(["set-password", "--email", user.email]) == 0

    out = capsys.readouterr().out
    assert out.strip() == f"Password updated for {user.email}."
    assert NEW_PASSWORD not in out
    assert asked == ["New password: ", "Repeat the new password: "]
    assert login(user.email, NEW_PASSWORD) == 200
    assert login(user.email, TEST_PASSWORD) == 401


def test_mismatched_passwords_change_nothing(make_user, prompts):
    user = make_user("ADMIN")
    prompts(NEW_PASSWORD, NEW_PASSWORD + "x")

    with pytest.raises(SystemExit, match="do not match"):
        cli.main(["set-password", "--email", user.email])

    assert login(user.email, TEST_PASSWORD) == 200


@pytest.mark.parametrize("password", ["short", "x" * 129])
def test_password_length_is_enforced(make_user, prompts, password):
    user = make_user("ADMIN")
    prompts(password, password)

    with pytest.raises(SystemExit, match="8-128 characters"):
        cli.main(["set-password", "--email", user.email])

    assert login(user.email, TEST_PASSWORD) == 200


def test_unknown_email_is_rejected_before_prompting(prompts):
    asked = prompts()

    with pytest.raises(SystemExit, match="No user is registered"):
        cli.main(["set-password", "--email", "nobody.cli@example.com"])

    assert asked == []


def test_inactive_account_is_updated_with_a_warning(db, make_user):
    user = make_user("ADMIN", is_active=False)

    message = cli.set_password(db, user.email, NEW_PASSWORD)

    assert "inactive" in message
    assert login(user.email, NEW_PASSWORD) == 403


# --------------------------------------------------------------------------- #
# Day 29: role changes from the command line are audited
# --------------------------------------------------------------------------- #

def test_cli_role_changes_are_audited(db, make_user):
    from sqlalchemy import select

    from app.models.audit import AuditLog

    user = make_user()
    make_user("ADMIN")  # keeps an active administrator

    cli.assign_role(db, user.email, "manager")
    cli.revoke_role(db, user.email, "MANAGER")

    db.expire_all()
    rows = db.scalars(select(AuditLog).where(AuditLog.resource_id == user.id).order_by(AuditLog.created_at)).all()
    assert [(r.action, r.new_values["role"], r.new_values["via"]) for r in rows] == [
        ("ROLE_ASSIGNED", "MANAGER", "cli"),
        ("ROLE_REVOKED", "MANAGER", "cli"),
    ]
    assert all(r.user_id is None for r in rows)  # no signed-in actor on the command line


def test_cli_cannot_remove_the_last_active_admin(db, make_user):
    from sqlalchemy import select, update

    from app.models.identity import Role, User, UserRole

    only = make_user("ADMIN")
    # Deactivate every other administrator for this check.
    admin_ids = select(UserRole.user_id).join(Role, Role.id == UserRole.role_id).where(Role.name == "ADMIN")
    db.execute(update(User).where(User.id.in_(admin_ids), User.id != only.id).values(is_active=False))
    db.commit()

    with pytest.raises(SystemExit, match="last active administrator"):
        cli.revoke_role(db, only.email, "ADMIN")

    assert cli.show_roles(db, only.email) == f"{only.email}: ADMIN"
