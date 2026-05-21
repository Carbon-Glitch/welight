"""drop legacy relationship memory helper columns

Revision ID: 20260513_0010
Revises: 20260513_0009
Create Date: 2026-05-13 19:45:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260513_0010"
down_revision = "20260513_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("user_npc_memories", "current_preoccupations_json")
    op.drop_column("user_npc_memories", "experienced_events_json")
    op.drop_column("user_npc_memories", "memory_anchors_json")


def downgrade() -> None:
    op.add_column(
        "user_npc_memories",
        sa.Column("memory_anchors_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
    )
    op.add_column(
        "user_npc_memories",
        sa.Column("experienced_events_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
    )
    op.add_column(
        "user_npc_memories",
        sa.Column("current_preoccupations_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
    )
