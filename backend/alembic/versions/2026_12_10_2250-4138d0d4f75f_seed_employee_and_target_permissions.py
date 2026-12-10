"""seed employee and target permissions

Adds the employee:* (departments and employees) and target:* (sales targets)
permissions and grants them to match require_role() in
app/api/{departments,employees,sales_targets}.py:
every role can read, ADMIN and MANAGER can create and update, ADMIN can delete.
Idempotent (ON CONFLICT DO NOTHING).

Revision ID: 4138d0d4f75f
Revises: 09f1eb4da97a
Create Date: 2026-12-10 22:50:41.218806

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4138d0d4f75f'
down_revision: Union[str, Sequence[str], None] = '09f1eb4da97a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


RESOURCES = ("employee", "target")
ACTIONS = ("create", "read", "update", "delete")

GRANTS = {
    "ADMIN": [f"{r}:{a}" for r in RESOURCES for a in ACTIONS],
    "MANAGER": [f"{r}:{a}" for r in RESOURCES for a in ("create", "read", "update")],
    "SALES": [f"{r}:read" for r in RESOURCES],
    "ANALYST": [f"{r}:read" for r in RESOURCES],
}


def upgrade() -> None:
    """Insert the permissions and grant them to the existing roles."""
    conn = op.get_bind()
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
    """Remove the grants and the permissions."""
    conn = op.get_bind()
    names = [f"{r}:{a}" for r in RESOURCES for a in ACTIONS]
    conn.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT id FROM permissions WHERE name = ANY(:names))"
        ),
        {"names": names},
    )
    conn.execute(sa.text("DELETE FROM permissions WHERE name = ANY(:names)"), {"names": names})
