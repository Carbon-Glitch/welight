"""add feed posts and queue

Revision ID: 20260508_0004
Revises: 20260508_0003
Create Date: 2026-05-08 00:30:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260508_0004"
down_revision = "20260508_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "feed_posts",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("npc_id", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("visibility", sa.String(length=16), nullable=False, server_default="public"),
        sa.Column("emotion", sa.String(length=16), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("content_type", sa.String(length=16), nullable=False, server_default="text"),
        sa.Column("teaser", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("asset_emoji", sa.String(length=16), nullable=False, server_default=""),
        sa.Column("asset_label", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("asset_tone", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("image_url", sa.Text(), nullable=False, server_default=""),
        sa.Column("image_prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("unlock_npc_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("reactions_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("published_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_feed_posts_user_id", "feed_posts", ["user_id"], unique=False)
    op.create_index("ix_feed_posts_npc_id", "feed_posts", ["npc_id"], unique=False)
    op.create_index("ix_feed_posts_source", "feed_posts", ["source"], unique=False)
    op.create_index("ix_feed_posts_published_at", "feed_posts", ["published_at"], unique=False)
    op.create_index("ix_feed_posts_created_at", "feed_posts", ["created_at"], unique=False)

    op.create_table(
        "feed_queue",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("npc_id", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("visibility", sa.String(length=16), nullable=False, server_default="public"),
        sa.Column("unlock_npc_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("delivered_post_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_feed_queue_user_id", "feed_queue", ["user_id"], unique=False)
    op.create_index("ix_feed_queue_npc_id", "feed_queue", ["npc_id"], unique=False)
    op.create_index("ix_feed_queue_source", "feed_queue", ["source"], unique=False)
    op.create_index("ix_feed_queue_scheduled_for", "feed_queue", ["scheduled_for"], unique=False)
    op.create_index("ix_feed_queue_status", "feed_queue", ["status"], unique=False)
    op.create_index("ix_feed_queue_created_at", "feed_queue", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_feed_queue_created_at", table_name="feed_queue")
    op.drop_index("ix_feed_queue_status", table_name="feed_queue")
    op.drop_index("ix_feed_queue_scheduled_for", table_name="feed_queue")
    op.drop_index("ix_feed_queue_source", table_name="feed_queue")
    op.drop_index("ix_feed_queue_npc_id", table_name="feed_queue")
    op.drop_index("ix_feed_queue_user_id", table_name="feed_queue")
    op.drop_table("feed_queue")

    op.drop_index("ix_feed_posts_created_at", table_name="feed_posts")
    op.drop_index("ix_feed_posts_published_at", table_name="feed_posts")
    op.drop_index("ix_feed_posts_source", table_name="feed_posts")
    op.drop_index("ix_feed_posts_npc_id", table_name="feed_posts")
    op.drop_index("ix_feed_posts_user_id", table_name="feed_posts")
    op.drop_table("feed_posts")
