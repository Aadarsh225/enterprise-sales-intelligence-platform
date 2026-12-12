"""add import batches

Records every CSV import run (validated, imported or rejected) with its row
counts and the rejected rows' errors. New table only; nothing existing changes.

Revision ID: 5b7e2c91d3a4
Revises: 4138d0d4f75f
Create Date: 2026-12-12 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '5b7e2c91d3a4'
down_revision: Union[str, Sequence[str], None] = '4138d0d4f75f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create import_batches."""
    op.create_table(
        'import_batches',
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('resource_type', sa.String(length=50), nullable=False),
        sa.Column('file_name', sa.String(length=255), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('dry_run', sa.Boolean(), nullable=False),
        sa.Column('total_rows', sa.Integer(), nullable=False),
        sa.Column('valid_rows', sa.Integer(), nullable=False),
        sa.Column('imported_rows', sa.Integer(), nullable=False),
        sa.Column('rejected_rows', sa.Integer(), nullable=False),
        sa.Column('errors', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("resource_type IN ('customers', 'products')", name=op.f('ck_import_batches_resource_type')),
        sa.CheckConstraint("status IN ('VALIDATED', 'IMPORTED', 'REJECTED')", name=op.f('ck_import_batches_status')),
        sa.CheckConstraint(
            'total_rows >= 0 AND valid_rows >= 0 AND imported_rows >= 0 AND rejected_rows >= 0',
            name=op.f('ck_import_batches_row_counts_non_negative'),
        ),
        sa.ForeignKeyConstraint(
            ['created_by'], ['users.id'], name=op.f('fk_import_batches_created_by_users'), ondelete='SET NULL'
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_import_batches')),
    )
    op.create_index(op.f('ix_import_batches_created_by'), 'import_batches', ['created_by'], unique=False)
    op.create_index(op.f('ix_import_batches_resource_type'), 'import_batches', ['resource_type'], unique=False)


def downgrade() -> None:
    """Drop import_batches."""
    op.drop_index(op.f('ix_import_batches_resource_type'), table_name='import_batches')
    op.drop_index(op.f('ix_import_batches_created_by'), table_name='import_batches')
    op.drop_table('import_batches')
