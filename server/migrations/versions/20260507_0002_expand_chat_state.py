"""expand chat state for narrative snapshots

Revision ID: 20260507_0002
Revises: 20260427_0001
Create Date: 2026-05-07 00:00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260507_0002"
down_revision = "20260427_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("npc_states", sa.Column("affinity", sa.Float(), nullable=False, server_default="0"))
    op.add_column("npc_states", sa.Column("tension", sa.Float(), nullable=False, server_default="0"))
    op.add_column("npc_states", sa.Column("mystery", sa.Float(), nullable=False, server_default="0"))
    op.add_column("npc_states", sa.Column("memory_summary", sa.Text(), nullable=False, server_default=""))
    op.add_column("npc_states", sa.Column("memory_user_facts_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")))
    op.add_column("npc_states", sa.Column("memory_relationship_note", sa.Text(), nullable=False, server_default=""))
    op.add_column("npc_states", sa.Column("memory_impression_tags_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")))
    op.add_column("npc_states", sa.Column("memory_updated_at", sa.String(length=32), nullable=False, server_default=""))
    op.add_column("npc_states", sa.Column("memory_refreshed_at_user_turn", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("npc_states", sa.Column("ta_perception", sa.Text(), nullable=False, server_default=""))
    op.add_column("npc_states", sa.Column("experienced_events_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")))
    op.add_column("npc_states", sa.Column("memory_anchors_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")))
    op.add_column("npc_states", sa.Column("current_preoccupations_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")))
    op.add_column("npc_states", sa.Column("breakpoint_ended_by", sa.String(length=16), nullable=False, server_default=""))
    op.add_column("npc_states", sa.Column("breakpoint_ending_context", sa.Text(), nullable=False, server_default=""))
    op.add_column("npc_states", sa.Column("breakpoint_time_gap", sa.String(length=64), nullable=False, server_default=""))

    op.add_column("conversation_messages", sa.Column("interaction_fit", sa.String(length=16), nullable=False, server_default=""))
    op.add_column("conversation_messages", sa.Column("behavior_mode", sa.String(length=16), nullable=False, server_default=""))
    op.add_column("conversation_messages", sa.Column("state_changes_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")))
    op.add_column("conversation_messages", sa.Column("read_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("conversation_messages", "read_at")
    op.drop_column("conversation_messages", "state_changes_json")
    op.drop_column("conversation_messages", "behavior_mode")
    op.drop_column("conversation_messages", "interaction_fit")

    op.drop_column("npc_states", "breakpoint_time_gap")
    op.drop_column("npc_states", "breakpoint_ending_context")
    op.drop_column("npc_states", "breakpoint_ended_by")
    op.drop_column("npc_states", "current_preoccupations_json")
    op.drop_column("npc_states", "memory_anchors_json")
    op.drop_column("npc_states", "experienced_events_json")
    op.drop_column("npc_states", "ta_perception")
    op.drop_column("npc_states", "memory_refreshed_at_user_turn")
    op.drop_column("npc_states", "memory_updated_at")
    op.drop_column("npc_states", "memory_impression_tags_json")
    op.drop_column("npc_states", "memory_relationship_note")
    op.drop_column("npc_states", "memory_user_facts_json")
    op.drop_column("npc_states", "memory_summary")
    op.drop_column("npc_states", "mystery")
    op.drop_column("npc_states", "tension")
    op.drop_column("npc_states", "affinity")
