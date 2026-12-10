"""add salesperson to orders

Adds an optional orders.salesperson_id referencing the employee credited with
the sale. Existing orders keep NULL. RESTRICT: an employee with orders cannot
be deleted (deactivate them instead).

Revision ID: 09f1eb4da97a
Revises: ad67d5edd364
Create Date: 2026-12-10 22:49:22.951334

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '09f1eb4da97a'
down_revision: Union[str, Sequence[str], None] = 'ad67d5edd364'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add orders.salesperson_id with its foreign key and index."""
    op.add_column('orders', sa.Column('salesperson_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f('fk_orders_salesperson_id_employees'),
        'orders',
        'employees',
        ['salesperson_id'],
        ['id'],
        ondelete='RESTRICT',
    )
    op.create_index(op.f('ix_orders_salesperson_id'), 'orders', ['salesperson_id'], unique=False)


def downgrade() -> None:
    """Remove orders.salesperson_id."""
    op.drop_index(op.f('ix_orders_salesperson_id'), table_name='orders')
    op.drop_constraint(op.f('fk_orders_salesperson_id_employees'), 'orders', type_='foreignkey')
    op.drop_column('orders', 'salesperson_id')
