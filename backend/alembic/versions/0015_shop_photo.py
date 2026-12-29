"""shop photo

Revision ID: 0015_shop_photo
Revises: 0014_owner
Create Date: 2026-12-29
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "0015_shop_photo"
down_revision: Union[str, None] = "0014_owner"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A foto da barbearia não é de nenhum usuário.
    op.alter_column("avatars", "user_id", nullable=True)
    op.add_column("shops", sa.Column("avatar_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("shops_avatar_id_fkey", "shops", "avatars", ["avatar_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_column("shops", "avatar_id")
    op.execute("DELETE FROM avatars WHERE user_id IS NULL")
    op.alter_column("avatars", "user_id", nullable=False)
