"""system owner and shop subscription

Revision ID: 0014_owner
Revises: 0013_shops
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "0014_owner"
down_revision: Union[str, None] = "0013_shops"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # As barbearias que já existem não estão em teste.
    op.add_column("shops", sa.Column("on_trial", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("shops", sa.Column("due_on", sa.Date(), nullable=True))
    op.add_column("shops", sa.Column("monthly_price_cents", sa.Integer(), nullable=True))
    op.add_column("shops", sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "owners",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("failed_login_attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("email", name="owners_email_key"),
    )
    op.create_table(
        "owner_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("owners.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("token_hash", sa.String(128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("token_hash", name="owner_sessions_token_hash_key"),
    )
    op.create_index("ix_owner_sessions_owner_id", "owner_sessions", ["owner_id"])


def downgrade() -> None:
    # Sem a coluna, uma barbearia suspensa voltaria a funcionar sem ninguém decidir isso.
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM shops WHERE suspended_at IS NOT NULL")):
        raise RuntimeError("há barbearia suspensa: reative-a antes de voltar")
    op.drop_table("owner_sessions")
    op.drop_table("owners")
    for column in ("suspended_at", "monthly_price_cents", "due_on", "on_trial"):
        op.drop_column("shops", column)
