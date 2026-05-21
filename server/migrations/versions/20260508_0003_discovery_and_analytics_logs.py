"""add discovery and analytics logs

Revision ID: 20260508_0003
Revises: 20260507_0002
Create Date: 2026-05-08 00:00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260508_0003"
down_revision = "20260507_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recommendation_logs",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("npc_id", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("strategy", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("user_profile_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("decision_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("feedback_status", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_recommendation_logs_user_id", "recommendation_logs", ["user_id"], unique=False)
    op.create_index("ix_recommendation_logs_npc_id", "recommendation_logs", ["npc_id"], unique=False)
    op.create_index("ix_recommendation_logs_source", "recommendation_logs", ["source"], unique=False)
    op.create_index("ix_recommendation_logs_created_at", "recommendation_logs", ["created_at"], unique=False)

    op.create_table(
        "shake_logs",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("npc_id", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False, server_default=""),
        sa.Column("strategy", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("greeted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("greeted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_shake_logs_user_id", "shake_logs", ["user_id"], unique=False)
    op.create_index("ix_shake_logs_npc_id", "shake_logs", ["npc_id"], unique=False)
    op.create_index("ix_shake_logs_action", "shake_logs", ["action"], unique=False)
    op.create_index("ix_shake_logs_created_at", "shake_logs", ["created_at"], unique=False)

    op.create_table(
        "analytics_events",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("npc_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("session_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_analytics_events_user_id", "analytics_events", ["user_id"], unique=False)
    op.create_index("ix_analytics_events_event_type", "analytics_events", ["event_type"], unique=False)
    op.create_index("ix_analytics_events_npc_id", "analytics_events", ["npc_id"], unique=False)
    op.create_index("ix_analytics_events_session_id", "analytics_events", ["session_id"], unique=False)
    op.create_index("ix_analytics_events_created_at", "analytics_events", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_analytics_events_created_at", table_name="analytics_events")
    op.drop_index("ix_analytics_events_session_id", table_name="analytics_events")
    op.drop_index("ix_analytics_events_npc_id", table_name="analytics_events")
    op.drop_index("ix_analytics_events_event_type", table_name="analytics_events")
    op.drop_index("ix_analytics_events_user_id", table_name="analytics_events")
    op.drop_table("analytics_events")

    op.drop_index("ix_shake_logs_created_at", table_name="shake_logs")
    op.drop_index("ix_shake_logs_action", table_name="shake_logs")
    op.drop_index("ix_shake_logs_npc_id", table_name="shake_logs")
    op.drop_index("ix_shake_logs_user_id", table_name="shake_logs")
    op.drop_table("shake_logs")

    op.drop_index("ix_recommendation_logs_created_at", table_name="recommendation_logs")
    op.drop_index("ix_recommendation_logs_source", table_name="recommendation_logs")
    op.drop_index("ix_recommendation_logs_npc_id", table_name="recommendation_logs")
    op.drop_index("ix_recommendation_logs_user_id", table_name="recommendation_logs")
    op.drop_table("recommendation_logs")
