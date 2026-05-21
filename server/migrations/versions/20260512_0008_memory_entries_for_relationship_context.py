"""add memory entries for rolling relationship memories

Revision ID: 20260512_0008
Revises: 20260512_0007
Create Date: 2026-05-12 17:30:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260512_0008"
down_revision = "20260511_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "user_npc_memories",
        sa.Column("memory_entries_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
    )
    op.execute(
        """
        UPDATE user_npc_memories
        SET memory_entries_json =
            CASE
                WHEN COALESCE(memory_summary, '') <> ''
                    THEN json_build_array(memory_summary)
                ELSE '[]'::json
            END
        WHERE memory_entries_json::text = '[]'
        """
    )


def downgrade() -> None:
    op.drop_column("user_npc_memories", "memory_entries_json")
