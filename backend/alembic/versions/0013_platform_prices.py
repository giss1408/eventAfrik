"""prices set by the team

Revision ID: 0013
Revises: 0012
"""
from alembic import op
import sqlalchemy as sa


revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('platform_price',
        sa.Column('id', sa.Integer(), autoincrement=False, nullable=False),
        sa.Column('event_fee_xof', sa.BigInteger(), nullable=False),
        sa.Column('vendor_monthly_fee_xof', sa.BigInteger(), nullable=False),
        sa.Column('updated_by', sa.String(length=64), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('id = 1', name='ck_price_single_row'),
        sa.CheckConstraint('event_fee_xof between 0 and 10000000 and vendor_monthly_fee_xof between 0 and 10000000', name='ck_price_range'),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    op.drop_table('platform_price')
