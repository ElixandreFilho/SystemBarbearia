"""remember customers whose WhatsApp has no ninth digit

Revision ID: 0012_whatsapp_ninth
Revises: 0011_username
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0012_whatsapp_ninth"
down_revision: Union[str, None] = "0011_username"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("whatsapp_without_ninth", sa.Boolean(), nullable=False, server_default=sa.false())
    )


def downgrade() -> None:
    op.drop_column("users", "whatsapp_without_ninth")
