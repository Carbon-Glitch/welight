"""add social memory tables

Revision ID: 20260519_0001
Revises: 20260513_0010
Create Date: 2026-05-19 10:00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260519_0001"
down_revision = "2e8c2ffca8c0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "social_events",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("actor_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("target_npc_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("source_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_social_events_user_id", "social_events", ["user_id"], unique=False)
    op.create_index("ix_social_events_target_npc_id", "social_events", ["target_npc_id"], unique=False)
    op.create_index("ix_social_events_source_id", "social_events", ["source_id"], unique=False)
    op.create_index("ix_social_events_created_at", "social_events", ["created_at"], unique=False)

    op.create_table(
        "topic_anchors",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("npc_id", sa.String(length=64), nullable=False),
        sa.Column("source_post_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("owner_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("title", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("freshness_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("intimacy_weight", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_topic_anchors_user_id", "topic_anchors", ["user_id"], unique=False)
    op.create_index("ix_topic_anchors_npc_id", "topic_anchors", ["npc_id"], unique=False)
    op.create_index("ix_topic_anchors_source_post_id", "topic_anchors", ["source_post_id"], unique=False)
    op.create_index("ix_topic_anchors_updated_at", "topic_anchors", ["updated_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_topic_anchors_updated_at", table_name="topic_anchors")
    op.drop_index("ix_topic_anchors_source_post_id", table_name="topic_anchors")
    op.drop_index("ix_topic_anchors_npc_id", table_name="topic_anchors")
    op.drop_index("ix_topic_anchors_user_id", table_name="topic_anchors")
    op.drop_table("topic_anchors")

    op.drop_index("ix_social_events_created_at", table_name="social_events")
    op.drop_index("ix_social_events_source_id", table_name="social_events")
    op.drop_index("ix_social_events_target_npc_id", table_name="social_events")
    op.drop_index("ix_social_events_user_id", table_name="social_events")
    op.drop_table("social_events")
