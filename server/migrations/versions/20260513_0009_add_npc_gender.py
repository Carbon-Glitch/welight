"""add structured gender to npc definitions

Revision ID: 20260513_0009
Revises: 20260512_0008
Create Date: 2026-05-13 00:00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260513_0009"
down_revision = "20260512_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("npcs", sa.Column("gender", sa.String(length=16), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("npcs", "gender")
