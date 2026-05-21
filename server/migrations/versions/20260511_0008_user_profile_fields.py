"""add nickname, gender, red_packet_balance to user_sessions

Revision ID: 20260511_0008
Revises: 20260512_0007
Create Date: 2026-05-11 16:00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260511_0008"
down_revision = "20260512_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "user_sessions",
        sa.Column("nickname", sa.String(length=64), nullable=False, server_default=""),
    )
    op.add_column(
        "user_sessions",
        sa.Column("gender", sa.String(length=16), nullable=False, server_default=""),
    )
    op.add_column(
        "user_sessions",
        sa.Column("red_packet_balance", sa.Float(), nullable=False, server_default="888888"),
    )


def downgrade() -> None:
    op.drop_column("user_sessions", "red_packet_balance")
    op.drop_column("user_sessions", "gender")
    op.drop_column("user_sessions", "nickname")
