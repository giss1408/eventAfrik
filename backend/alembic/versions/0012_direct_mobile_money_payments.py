"""direct mobile money payments

Revision ID: 0012
Revises: 0011
"""
from alembic import op
import sqlalchemy as sa


revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None

_PAYMENT_TABLES = (("contribution", "ck_contribution_status"), ("invoice_payment", "ck_ipay_status"))


def _statuses(statuses: str) -> None:
    for table, name in _PAYMENT_TABLES:
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"status in ({statuses})")


def upgrade() -> None:
    # 'declared': the payer says she paid, the recipient has not confirmed yet
    _statuses("'pending','declared','succeeded','failed','expired','disputed'")
    op.create_table('platform_fee',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('public_ref', sa.String(length=20), nullable=False),
    sa.Column('kind', sa.String(length=12), nullable=False),
    sa.Column('event_id', sa.Integer(), nullable=True),
    sa.Column('vendor_id', sa.Integer(), nullable=True),
    sa.Column('amount_xof', sa.BigInteger(), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('payer_id', sa.Integer(), nullable=False),
    sa.Column('payer_phone_enc', sa.LargeBinary(), nullable=False),
    sa.Column('covers_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("(kind = 'event' and event_id is not null and vendor_id is null) or (kind = 'vendor_month' and vendor_id is not null and event_id is null)", name='ck_fee_subject'),
    sa.CheckConstraint("status in ('pending','declared','succeeded','expired','disputed')", name='ck_fee_status'),
    sa.CheckConstraint('amount_xof > 0', name='ck_fee_amount'),
    sa.ForeignKeyConstraint(['event_id'], ['event.id'], ),
    sa.ForeignKeyConstraint(['payer_id'], ['person.id'], ),
    sa.ForeignKeyConstraint(['vendor_id'], ['vendor.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('public_ref')
    )
    op.create_index('ix_fee_status', 'platform_fee', ['status'], unique=False)
    op.create_index(op.f('ix_platform_fee_event_id'), 'platform_fee', ['event_id'], unique=False)
    op.create_index(op.f('ix_platform_fee_payer_id'), 'platform_fee', ['payer_id'], unique=False)
    op.create_index(op.f('ix_platform_fee_vendor_id'), 'platform_fee', ['vendor_id'], unique=False)
    op.create_table('wallet',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('owner_kind', sa.String(length=8), nullable=False),
    sa.Column('event_id', sa.Integer(), nullable=True),
    sa.Column('vendor_id', sa.Integer(), nullable=True),
    sa.Column('member_id', sa.Integer(), nullable=True),
    sa.Column('operator', sa.String(length=10), nullable=False),
    sa.Column('number_enc', sa.LargeBinary(), nullable=False),
    sa.Column('holder_name', sa.String(length=80), nullable=False),
    sa.Column('status', sa.String(length=8), nullable=False),
    sa.Column('created_by', sa.String(length=64), nullable=False),
    sa.Column('approved_by', sa.String(length=64), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(owner_kind = 'event' and event_id is not null and vendor_id is null and member_id is not null) or (owner_kind = 'vendor' and vendor_id is not null and event_id is null) or (owner_kind = 'platform' and event_id is null and vendor_id is null)", name='ck_wallet_owner'),
    sa.CheckConstraint("operator in ('wave','orange','mtn','moov')", name='ck_wallet_operator'),
    sa.CheckConstraint("status in ('proposed','active','retired')", name='ck_wallet_status'),
    sa.ForeignKeyConstraint(['event_id'], ['event.id'], ),
    sa.ForeignKeyConstraint(['member_id'], ['event_member.id'], ),
    sa.ForeignKeyConstraint(['vendor_id'], ['vendor.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_wallet_event_id'), 'wallet', ['event_id'], unique=False)
    op.create_index(op.f('ix_wallet_vendor_id'), 'wallet', ['vendor_id'], unique=False)
    op.create_index('uq_wallet_event_active', 'wallet', ['event_id', 'operator'], unique=True, postgresql_where=sa.text("status = 'active' and owner_kind = 'event'"))
    op.create_index('uq_wallet_platform_active', 'wallet', ['operator'], unique=True, postgresql_where=sa.text("status = 'active' and owner_kind = 'platform'"))
    op.create_index('uq_wallet_vendor_active', 'wallet', ['vendor_id', 'operator'], unique=True, postgresql_where=sa.text("status = 'active' and owner_kind = 'vendor'"))
    op.create_table('direct_transfer',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('public_ref', sa.String(length=20), nullable=False),
    sa.Column('wallet_id', sa.Integer(), nullable=False),
    sa.Column('contribution_id', sa.Integer(), nullable=True),
    sa.Column('invoice_payment_id', sa.Integer(), nullable=True),
    sa.Column('fee_id', sa.Integer(), nullable=True),
    sa.Column('payer_phone_enc', sa.LargeBinary(), nullable=True),
    sa.Column('txn_id', sa.String(length=40), nullable=True),
    sa.Column('declared_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decided_by', sa.String(length=64), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('num_nonnulls(contribution_id, invoice_payment_id, fee_id) = 1', name='ck_transfer_one_subject'),
    sa.ForeignKeyConstraint(['contribution_id'], ['contribution.id'], ),
    sa.ForeignKeyConstraint(['fee_id'], ['platform_fee.id'], ),
    sa.ForeignKeyConstraint(['invoice_payment_id'], ['invoice_payment.id'], ),
    sa.ForeignKeyConstraint(['wallet_id'], ['wallet.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('contribution_id'),
    sa.UniqueConstraint('fee_id'),
    sa.UniqueConstraint('invoice_payment_id'),
    sa.UniqueConstraint('public_ref')
    )
    op.create_index(op.f('ix_direct_transfer_wallet_id'), 'direct_transfer', ['wallet_id'], unique=False)


def downgrade() -> None:
    for table, _ in _PAYMENT_TABLES:
        op.execute(f"update {table} set status = 'pending' where status = 'declared'")
    _statuses("'pending','succeeded','failed','expired','disputed'")
    op.drop_index(op.f('ix_direct_transfer_wallet_id'), table_name='direct_transfer')
    op.drop_table('direct_transfer')
    op.drop_index('uq_wallet_vendor_active', table_name='wallet', postgresql_where=sa.text("status = 'active' and owner_kind = 'vendor'"))
    op.drop_index('uq_wallet_platform_active', table_name='wallet', postgresql_where=sa.text("status = 'active' and owner_kind = 'platform'"))
    op.drop_index('uq_wallet_event_active', table_name='wallet', postgresql_where=sa.text("status = 'active' and owner_kind = 'event'"))
    op.drop_index(op.f('ix_wallet_vendor_id'), table_name='wallet')
    op.drop_index(op.f('ix_wallet_event_id'), table_name='wallet')
    op.drop_table('wallet')
    op.drop_index(op.f('ix_platform_fee_vendor_id'), table_name='platform_fee')
    op.drop_index(op.f('ix_platform_fee_payer_id'), table_name='platform_fee')
    op.drop_index(op.f('ix_platform_fee_event_id'), table_name='platform_fee')
    op.drop_index('ix_fee_status', table_name='platform_fee')
    op.drop_table('platform_fee')
