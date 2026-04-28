"""init infra tables

Revision ID: 20260427_0001
Revises: None
Create Date: 2026-04-27 00:00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260427_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("client_id", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_user_sessions_client_id", "user_sessions", ["client_id"], unique=True)

    op.create_table(
        "npc_states",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("npc_id", sa.String(length=64), nullable=False),
        sa.Column("trust", sa.Float(), nullable=False, server_default="0"),
        sa.Column("value", sa.Float(), nullable=False, server_default="0"),
        sa.Column("availability", sa.Float(), nullable=False, server_default="0"),
        sa.Column("dopamine", sa.Float(), nullable=False, server_default="0"),
        sa.Column("cortisol", sa.Float(), nullable=False, server_default="0"),
        sa.Column("oxytocin", sa.Float(), nullable=False, server_default="0"),
        sa.Column("serotonin", sa.Float(), nullable=False, server_default="0"),
        sa.Column("fear_of_loss", sa.Float(), nullable=False, server_default="0"),
        sa.Column("relationship_stage", sa.String(length=32), nullable=False, server_default="Stage 1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_npc_states_user_id", "npc_states", ["user_id"], unique=False)
    op.create_index("ix_npc_states_npc_id", "npc_states", ["npc_id"], unique=False)

    op.create_table(
        "conversation_messages",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("conversation_id", sa.String(length=64), nullable=False),
        sa.Column("sender_type", sa.String(length=16), nullable=False),
        sa.Column("sender_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("content_type", sa.String(length=16), nullable=False, server_default="text"),
        sa.Column("text", sa.Text(), nullable=False, server_default=""),
        sa.Column("asset_id", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="sent"),
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_conversation_messages_conversation_id", "conversation_messages", ["conversation_id"], unique=False)
    op.create_index("ix_conversation_messages_created_at", "conversation_messages", ["created_at"], unique=False)

    op.create_table(
        "scheduled_jobs",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("queue_name", sa.String(length=128), nullable=False),
        sa.Column("job_name", sa.String(length=128), nullable=False),
        sa.Column("npc_id", sa.String(length=64), nullable=False),
        sa.Column("preview_text", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("trigger", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_scheduled_jobs_queue_name", "scheduled_jobs", ["queue_name"], unique=False)
    op.create_index("ix_scheduled_jobs_job_name", "scheduled_jobs", ["job_name"], unique=False)
    op.create_index("ix_scheduled_jobs_npc_id", "scheduled_jobs", ["npc_id"], unique=False)
    op.create_index("ix_scheduled_jobs_scheduled_for", "scheduled_jobs", ["scheduled_for"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_scheduled_jobs_scheduled_for", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_npc_id", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_job_name", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_queue_name", table_name="scheduled_jobs")
    op.drop_table("scheduled_jobs")

    op.drop_index("ix_conversation_messages_created_at", table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_conversation_id", table_name="conversation_messages")
    op.drop_table("conversation_messages")

    op.drop_index("ix_npc_states_npc_id", table_name="npc_states")
    op.drop_index("ix_npc_states_user_id", table_name="npc_states")
    op.drop_table("npc_states")

    op.drop_index("ix_user_sessions_client_id", table_name="user_sessions")
    op.drop_table("user_sessions")
