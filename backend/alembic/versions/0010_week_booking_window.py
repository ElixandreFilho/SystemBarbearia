"""open a full week for customer bookings

Revision ID: 0010_week_window
Revises: 0009_avatars
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op


revision: str = "0010_week_window"
down_revision: Union[str, None] = "0009_avatars"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Hoje e mais 6 dias. Só muda quem ainda está no padrão antigo.
    op.alter_column("barbershop_settings", "booking_window_days", server_default="6")
    op.execute("UPDATE barbershop_settings SET booking_window_days = 6 WHERE booking_window_days = 2")


def downgrade() -> None:
    # Os períodos já salvos ficam como estão: não dá para saber quais eram o padrão.
    op.alter_column("barbershop_settings", "booking_window_days", server_default="2")
