"""add username, temporary password and digits-only phones

Revision ID: 0011_username
Revises: 0010_week_window
Create Date: 2026-12-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0011_username"
down_revision: Union[str, None] = "0010_week_window"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("username", sa.String(30), nullable=True))
    op.create_unique_constraint("users_username_key", "users", ["username"])
    op.add_column("users", sa.Column("temporary_password_expires_at", sa.DateTime(timezone=True), nullable=True))
    # Telefones passam a guardar só DDD e número. Fica como estava o que ficaria vazio ou repetido.
    op.execute(
        r"""
        WITH digits AS (
            SELECT id, regexp_replace(phone, '\D', '', 'g') AS value FROM users WHERE phone IS NOT NULL
        ), clean AS (
            SELECT id, CASE WHEN value ~ '^55\d{10,11}$' THEN substr(value, 3) ELSE value END AS value FROM digits
        )
        UPDATE users SET phone = clean.value FROM clean
        WHERE users.id = clean.id AND clean.value <> '' AND users.phone <> clean.value
          AND (SELECT count(*) FROM clean other WHERE other.value = clean.value) = 1
        """
    )


def downgrade() -> None:
    # Os telefones ficam só com números: a formatação antiga não foi guardada.
    op.drop_column("users", "temporary_password_expires_at")
    op.drop_constraint("users_username_key", "users", type_="unique")
    op.drop_column("users", "username")
