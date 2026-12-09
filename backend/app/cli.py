"""Administrative commands for managing user roles.

Roles can only be granted by someone with access to the server and database,
never through the public API. Run from the backend directory:

    .\\venv\\Scripts\\python.exe -m app.cli assign-role --email admin@example.com --role ADMIN
    .\\venv\\Scripts\\python.exe -m app.cli revoke-role --email admin@example.com --role ADMIN
    .\\venv\\Scripts\\python.exe -m app.cli show-roles --email admin@example.com
    .\\venv\\Scripts\\python.exe -m app.cli list-roles
"""
import argparse
import sys

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.permissions import get_user_role_names
from app.db.session import SessionLocal
from app.models.identity import Role, User, UserRole


def _get_user(db: Session, email: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        raise SystemExit(f"No user is registered with email {email!r}.")
    return user


def _get_role(db: Session, name: str) -> Role:
    role = db.scalar(select(Role).where(Role.name == name.upper()))
    if role is None:
        names = ", ".join(db.scalars(select(Role.name).order_by(Role.name)))
        raise SystemExit(f"Unknown role {name!r}. Available roles: {names}")
    return role


def assign_role(db: Session, email: str, role_name: str) -> str:
    user, role = _get_user(db, email), _get_role(db, role_name)
    if db.get(UserRole, (user.id, role.id)) is not None:
        return f"{email} already has role {role.name}."
    db.add(UserRole(user_id=user.id, role_id=role.id))
    db.commit()
    return f"Assigned role {role.name} to {email}."


def revoke_role(db: Session, email: str, role_name: str) -> str:
    user, role = _get_user(db, email), _get_role(db, role_name)
    result = db.execute(
        delete(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role.id)
    )
    db.commit()
    if result.rowcount == 0:
        return f"{email} did not have role {role.name}."
    return f"Revoked role {role.name} from {email}."


def show_roles(db: Session, email: str) -> str:
    user = _get_user(db, email)
    roles = sorted(get_user_role_names(db, user.id))
    return f"{email}: {', '.join(roles) if roles else 'no roles'}"


def list_roles(db: Session) -> str:
    return "\n".join(
        f"{role.name}: {role.description}"
        for role in db.scalars(select(Role).order_by(Role.name))
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("assign-role", "revoke-role"):
        sub = commands.add_parser(name)
        sub.add_argument("--email", required=True)
        sub.add_argument("--role", required=True)
    commands.add_parser("show-roles").add_argument("--email", required=True)
    commands.add_parser("list-roles")
    args = parser.parse_args(argv)

    with SessionLocal() as db:
        if args.command == "assign-role":
            print(assign_role(db, args.email, args.role))
        elif args.command == "revoke-role":
            print(revoke_role(db, args.email, args.role))
        elif args.command == "show-roles":
            print(show_roles(db, args.email))
        else:
            print(list_roles(db))
    return 0


if __name__ == "__main__":
    sys.exit(main())
