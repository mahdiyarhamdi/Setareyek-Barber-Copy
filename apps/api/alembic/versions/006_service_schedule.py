"""Add service day templates and overrides for flexible scheduling

Revision ID: 006
Revises: 005
Create Date: 2025-09-21 12:00:00.000000

"""
from typing import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '006'
down_revision = '005'
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "service_day_templates",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False, unique=True),
        sa.Column("slot_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("intervals", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.sql.expression.true()),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "service_day_overrides",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("date", sa.Date(), nullable=False, unique=True),
        sa.Column("slot_minutes", sa.Integer(), nullable=True),
        sa.Column("intervals", sa.JSON(), nullable=True),
        sa.Column("is_closed", sa.Boolean(), nullable=False, server_default=sa.sql.expression.false()),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # Seed default template for Tuesdays (weekday=1) matching the legacy schedule
    service_day_templates = sa.table(
        "service_day_templates",
        sa.column("weekday", sa.Integer()),
        sa.column("slot_minutes", sa.Integer()),
        sa.column("intervals", sa.JSON()),
        sa.column("is_active", sa.Boolean()),
    )

    op.bulk_insert(
        service_day_templates,
        [
            {
                "weekday": 1,  # Tuesday
                "slot_minutes": 30,
                "intervals": [
                    {"start": "09:30", "end": "12:00"},
                    {"start": "13:00", "end": "18:00"},
                ],
                "is_active": True,
            }
        ],
    )


def downgrade() -> None:
    op.drop_table("service_day_overrides")

    op.drop_table("service_day_templates")
