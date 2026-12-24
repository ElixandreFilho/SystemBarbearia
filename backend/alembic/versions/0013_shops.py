"""separate data by shop

Revision ID: 0013_shops
Revises: 0012_whatsapp_ninth
Create Date: 2026-12-24
"""

import re
import unicodedata
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "0013_shops"
down_revision: Union[str, None] = "0012_whatsapp_ninth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ("users", "services", "barbershop_settings", "business_hours", "special_dates", "blocked_slots", "appointments")


def make_slug(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:50].strip("-")
    return slug if slug.startswith("barbearia") else f"barbearia-{slug}".strip("-")


def upgrade() -> None:
    op.create_table(
        "shops",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(60), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("slug", name="shops_slug_key"),
    )
    # Tudo o que já existe passa a ser da primeira barbearia.
    connection = op.get_bind()
    name = connection.scalar(sa.text("SELECT name FROM barbershop_settings ORDER BY id LIMIT 1")) or "Barbearia"
    first = uuid.uuid4()
    connection.execute(sa.text("INSERT INTO shops (id, slug) VALUES (:id, :slug)"), {"id": first, "slug": make_slug(name)})
    connection.execute(
        sa.text("DELETE FROM barbershop_settings WHERE id <> (SELECT min(id) FROM barbershop_settings)")
    )
    for table in TABLES:
        op.add_column(table, sa.Column("shop_id", postgresql.UUID(as_uuid=True), nullable=True))
        connection.execute(sa.text(f"UPDATE {table} SET shop_id = :id"), {"id": first})
        op.alter_column(table, "shop_id", nullable=False)
        op.create_foreign_key(f"{table}_shop_id_fkey", table, "shops", ["shop_id"], ["id"])

    op.drop_column("barbershop_settings", "id")
    op.create_primary_key("barbershop_settings_pkey", "barbershop_settings", ["shop_id"])

    for column in ("email", "phone", "username"):
        op.drop_constraint(f"users_{column}_key", "users", type_="unique")
        op.create_unique_constraint(f"users_shop_{column}_key", "users", ["shop_id", column])
    op.drop_constraint("special_dates_date_key", "special_dates", type_="unique")
    op.create_unique_constraint("special_dates_shop_date_key", "special_dates", ["shop_id", "date"])
    # O próprio banco recusa um agendamento com cliente de outra barbearia.
    op.create_unique_constraint("users_id_shop_key", "users", ["id", "shop_id"])
    op.drop_constraint("appointments_customer_id_fkey", "appointments", type_="foreignkey")
    op.create_foreign_key(
        "appointments_customer_shop_fkey", "appointments", "users", ["customer_id", "shop_id"], ["id", "shop_id"]
    )
    op.drop_index("ix_appointments_date", table_name="appointments")
    op.create_index("ix_appointments_shop_date", "appointments", ["shop_id", "date"])
    for table in ("services", "business_hours", "blocked_slots"):
        op.create_index(f"ix_{table}_shop_id", table, ["shop_id"])


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM shops")) > 1:
        raise RuntimeError("há mais de uma barbearia: voltar misturaria os dados delas")
    for table in ("services", "business_hours", "blocked_slots"):
        op.drop_index(f"ix_{table}_shop_id", table_name=table)
    op.drop_index("ix_appointments_shop_date", table_name="appointments")
    op.create_index("ix_appointments_date", "appointments", ["date"])
    op.drop_constraint("appointments_customer_shop_fkey", "appointments", type_="foreignkey")
    op.create_foreign_key("appointments_customer_id_fkey", "appointments", "users", ["customer_id"], ["id"])
    op.drop_constraint("users_id_shop_key", "users", type_="unique")
    op.drop_constraint("special_dates_shop_date_key", "special_dates", type_="unique")
    op.create_unique_constraint("special_dates_date_key", "special_dates", ["date"])
    for column in ("email", "phone", "username"):
        op.drop_constraint(f"users_shop_{column}_key", "users", type_="unique")
        op.create_unique_constraint(f"users_{column}_key", "users", [column])
    op.drop_constraint("barbershop_settings_pkey", "barbershop_settings", type_="primary")
    op.add_column("barbershop_settings", sa.Column("id", sa.Integer(), server_default="1", nullable=False))
    op.create_primary_key("barbershop_settings_pkey", "barbershop_settings", ["id"])
    for table in TABLES:
        op.drop_column(table, "shop_id")
    op.drop_table("shops")
