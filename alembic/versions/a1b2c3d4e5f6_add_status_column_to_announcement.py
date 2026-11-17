"""add status column to announcement

Revision ID: a1b2c3d4e5f6
Revises: 6ad2d2c1352d
Create Date: 2026-11-16 02:21:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '6ad2d2c1352d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add status column to announcement table. 0=Draft, 1=Published, 2=Archived"""
    op.add_column('announcement', sa.Column('status', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    """Remove status column from announcement table."""
    op.drop_column('announcement', 'status')

