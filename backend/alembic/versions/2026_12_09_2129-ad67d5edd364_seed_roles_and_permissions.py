"""seed roles and permissions

Inserts the four application roles and the resource:action permissions, and
grants each role the permissions that match the API's require_role() rules
(Day 8-9 RBAC matrix). The inserts are idempotent (ON CONFLICT DO NOTHING).

Revision ID: ad67d5edd364
Revises: b396d1f2782c
Create Date: 2026-12-09 21:29:28.635282

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ad67d5edd364'
down_revision: Union[str, Sequence[str], None] = 'b396d1f2782c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


ROLES = {
    "ADMIN": "Full access, including deleting records",
    "MANAGER": "Manages customers, products and orders",
    "SALES": "Manages customers and orders; reads products",
    "ANALYST": "Read-only access for reporting and analysis",
}

RESOURCES = ("customer", "product", "order")
ACTIONS = ("create", "read", "update", "delete")

# role -> permissions, mirroring require_role() in app/api/{customers,products,orders}.py
GRANTS = {
    "ADMIN": [f"{r}:{a}" for r in RESOURCES for a in ACTIONS],
    "MANAGER": [
        "customer:create", "customer:read", "customer:update",
        "product:create", "product:read", "product:update",
        "order:create", "order:read", "order:update",
    ],
    "SALES": [
        "customer:create", "customer:read", "customer:update",
        "product:read",
        "order:create", "order:read", "order:update",
    ],
    "ANALYST": ["customer:read", "product:read", "order:read"],
}


def upgrade() -> None:
    """Seed roles, permissions and role_permissions."""
    conn = op.get_bind()

    for name, description in ROLES.items():
        conn.execute(
            sa.text(
                "INSERT INTO roles (name, description) VALUES (:name, :description) "
                "ON CONFLICT (name) DO NOTHING"
            ),
            {"name": name, "description": description},
        )

    for resource in RESOURCES:
        for action in ACTIONS:
            conn.execute(
                sa.text(
                    "INSERT INTO permissions (name, resource, action, description) "
                    "VALUES (:name, :resource, :action, :description) "
                    "ON CONFLICT (name) DO NOTHING"
                ),
                {
                    "name": f"{resource}:{action}",
                    "resource": resource,
                    "action": action,
                    "description": f"{action.capitalize()} {resource} records",
                },
            )

    for role, permissions in GRANTS.items():
        for permission in permissions:
            conn.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "SELECT r.id, p.id FROM roles r, permissions p "
                    "WHERE r.name = :role AND p.name = :permission "
                    "ON CONFLICT DO NOTHING"
                ),
                {"role": role, "permission": permission},
            )


def downgrade() -> None:
    """Remove the seeded grants, permissions and roles."""
    conn = op.get_bind()
    permission_names = [f"{r}:{a}" for r in RESOURCES for a in ACTIONS]
    conn.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT id FROM permissions WHERE name = ANY(:names))"
        ),
        {"names": permission_names},
    )
    conn.execute(sa.text("DELETE FROM permissions WHERE name = ANY(:names)"), {"names": permission_names})
    conn.execute(sa.text("DELETE FROM roles WHERE name = ANY(:names)"), {"names": list(ROLES)})
