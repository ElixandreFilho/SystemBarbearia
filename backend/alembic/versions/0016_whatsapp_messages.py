"""whatsapp messages written by the barber

Revision ID: 0016_whatsapp_messages
Revises: 0015_shop_photo
Create Date: 2026-12-29
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0016_whatsapp_messages"
down_revision: Union[str, None] = "0015_shop_photo"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("barbershop_settings", sa.Column("reminder_message", sa.Text(), nullable=True))
    op.add_column("barbershop_settings", sa.Column("cancellation_message", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("barbershop_settings", "cancellation_message")
    op.drop_column("barbershop_settings", "reminder_message")
