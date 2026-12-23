"""make the lunch break configurable

Revision ID: 0008_lunch_break
Revises: 0007_notifications
Create Date: 2026-12-22
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0008_lunch_break"
down_revision: Union[str, None] = "0007_notifications"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # O padrão mantém o almoço das 12h às 14h, que antes era fixo no código.
    op.add_column("barbershop_settings", sa.Column("lunch_start", sa.Time(), nullable=True, server_default="12:00"))
    op.add_column("barbershop_settings", sa.Column("lunch_end", sa.Time(), nullable=True, server_default="14:00"))
    op.create_check_constraint(
        "ck_barbershop_settings_lunch",
        "barbershop_settings",
        "(lunch_start IS NULL AND lunch_end IS NULL)"
        " OR (lunch_start IS NOT NULL AND lunch_end IS NOT NULL AND lunch_start < lunch_end)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_barbershop_settings_lunch", "barbershop_settings", type_="check")
    op.drop_column("barbershop_settings", "lunch_end")
    op.drop_column("barbershop_settings", "lunch_start")
