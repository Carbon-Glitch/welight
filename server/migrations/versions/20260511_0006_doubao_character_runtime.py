"""add structured doubao character runtime tables

Revision ID: 20260511_0006
Revises: 20260508_0005
Create Date: 2026-05-11 12:30:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260511_0006"
down_revision = "20260508_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversation_messages", sa.Column("user_id", sa.String(length=64), nullable=False, server_default=""))
    op.add_column("conversation_messages", sa.Column("npc_id", sa.String(length=64), nullable=False, server_default=""))
    op.add_column("conversation_messages", sa.Column("session_id", sa.String(length=64), nullable=False, server_default=""))
    op.add_column("conversation_messages", sa.Column("media_payload_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")))
    op.add_column("conversation_messages", sa.Column("visible_to_npc", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_index("ix_conversation_messages_user_id", "conversation_messages", ["user_id"], unique=False)
    op.create_index("ix_conversation_messages_npc_id", "conversation_messages", ["npc_id"], unique=False)
    op.create_index("ix_conversation_messages_session_id", "conversation_messages", ["session_id"], unique=False)
    op.execute("UPDATE conversation_messages SET user_id = 'guest-local' WHERE user_id = ''")
    op.execute("UPDATE conversation_messages SET npc_id = conversation_id WHERE npc_id = ''")
    op.execute("UPDATE conversation_messages SET session_id = conversation_id WHERE session_id = ''")
    op.execute(
        "UPDATE conversation_messages "
        "SET media_payload_json = metadata_json "
        "WHERE metadata_json IS NOT NULL AND media_payload_json::text = '{}'::text"
    )

    op.add_column("feed_posts", sa.Column("author_npc_id", sa.String(length=64), nullable=False, server_default=""))
    op.create_index("ix_feed_posts_author_npc_id", "feed_posts", ["author_npc_id"], unique=False)
    op.execute("UPDATE feed_posts SET author_npc_id = npc_id WHERE author_npc_id = ''")

    op.add_column("npcs", sa.Column("slug", sa.String(length=128), nullable=False, server_default=""))
    op.add_column("npcs", sa.Column("role_label", sa.String(length=128), nullable=False, server_default=""))
    op.add_column("npcs", sa.Column("core_tag_profile_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")))
    op.add_column("npcs", sa.Column("past_key_events_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")))
    op.add_column("npcs", sa.Column("secret_profile_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")))
    op.add_column("npcs", sa.Column("plotline_recommendations_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")))
    op.add_column("npcs", sa.Column("caring_style", sa.Text(), nullable=False, server_default=""))
    op.add_column("npcs", sa.Column("social_presence", sa.Text(), nullable=False, server_default=""))
    op.add_column("npcs", sa.Column("visual_impression", sa.Text(), nullable=False, server_default=""))
    op.add_column("npcs", sa.Column("topic_profile_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")))
    op.add_column("npcs", sa.Column("availability_profile_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")))
    op.add_column("npcs", sa.Column("visibility_boundary_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")))
    op.add_column("npcs", sa.Column("asset_profile_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")))
    op.add_column("npcs", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.execute("UPDATE npcs SET slug = id WHERE slug = ''")
    op.execute("UPDATE npcs SET role_label = occupation WHERE role_label = ''")
    op.execute(
        "UPDATE npcs "
        "SET secret_profile_json = json_build_object('core_secret', core_secret) "
        "WHERE secret_profile_json::text = '{}'::text"
    )
    op.create_index("ix_npcs_slug", "npcs", ["slug"], unique=True)

    op.create_table(
        "npc_secret_layers",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("npc_id", sa.String(length=64), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("dimension", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("shadow_hint", sa.Text(), nullable=False, server_default=""),
        sa.Column("full_secret", sa.Text(), nullable=False, server_default=""),
        sa.Column("unlock_rule_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_npc_secret_layers_npc_id", "npc_secret_layers", ["npc_id"], unique=False)

    op.create_table(
        "npc_social_edges",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("source_npc_id", sa.String(length=64), nullable=False),
        sa.Column("target_npc_id", sa.String(length=64), nullable=False),
        sa.Column("relationship_type", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("public_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("private_bias", sa.Text(), nullable=False, server_default=""),
        sa.Column("visibility_level", sa.String(length=16), nullable=False, server_default="public"),
        sa.Column("shared_context_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_npc_social_edges_source_npc_id", "npc_social_edges", ["source_npc_id"], unique=False)
    op.create_index("ix_npc_social_edges_target_npc_id", "npc_social_edges", ["target_npc_id"], unique=False)

    op.create_table(
        "user_npc_relationships",
        sa.Column("id", sa.String(length=96), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("npc_id", sa.String(length=64), nullable=False),
        sa.Column("relationship_stage_code", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("relationship_stage_label", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("trust", sa.Float(), nullable=False, server_default="0"),
        sa.Column("affinity", sa.Float(), nullable=False, server_default="0"),
        sa.Column("tension", sa.Float(), nullable=False, server_default="0"),
        sa.Column("mystery", sa.Float(), nullable=False, server_default="0"),
        sa.Column("relationship_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("last_breakpoint_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("last_breakpoint_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_visible_status", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("unlocked_secret_ids_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_user_npc_relationships_user_id", "user_npc_relationships", ["user_id"], unique=False)
    op.create_index("ix_user_npc_relationships_npc_id", "user_npc_relationships", ["npc_id"], unique=False)

    op.create_table(
        "user_npc_memories",
        sa.Column("id", sa.String(length=96), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("npc_id", sa.String(length=64), nullable=False),
        sa.Column("memory_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("ta_perception", sa.Text(), nullable=False, server_default=""),
        sa.Column("memory_anchors_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("experienced_events_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("current_preoccupations_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("refresh_source_turn", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_user_npc_memories_user_id", "user_npc_memories", ["user_id"], unique=False)
    op.create_index("ix_user_npc_memories_npc_id", "user_npc_memories", ["npc_id"], unique=False)

    op.execute(
        """
        INSERT INTO npc_secret_layers (id, npc_id, sort_order, dimension, shadow_hint, full_secret, unlock_rule_json, created_at)
        SELECT id, npc_id, sort_order, dimension, shadow_hint, full_secret, '{}'::json, created_at
        FROM npc_secret_levels
        ON CONFLICT (id) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO npc_social_edges (id, source_npc_id, target_npc_id, relationship_type, public_summary, private_bias, visibility_level, shared_context_json, created_at, updated_at)
        SELECT id, source_npc_id, target_npc_id, relationship_type, summary, shared_secret_hint, 'semi_public', '{}'::json, created_at, created_at
        FROM npc_relationships
        ON CONFLICT (id) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO user_npc_relationships (
            id, user_id, npc_id, relationship_stage_code, relationship_stage_label,
            trust, affinity, tension, mystery, relationship_summary, last_breakpoint_summary,
            last_visible_status, unlocked_secret_ids_json, created_at, updated_at
        )
        SELECT
            CONCAT(user_id, ':', npc_id),
            user_id,
            npc_id,
            LOWER(REPLACE(relationship_stage, ' ', '_')),
            relationship_stage,
            trust,
            affinity,
            tension,
            mystery,
            COALESCE(memory_relationship_note, ''),
            COALESCE(breakpoint_ending_context, ''),
            '',
            COALESCE(unlocked_secrets_json, '[]'::json),
            created_at,
            updated_at
        FROM npc_states
        ON CONFLICT (id) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO user_npc_memories (
            id, user_id, npc_id, memory_summary, ta_perception, memory_anchors_json,
            experienced_events_json, current_preoccupations_json, refresh_source_turn, updated_at
        )
        SELECT
            CONCAT(user_id, ':', npc_id),
            user_id,
            npc_id,
            COALESCE(memory_summary, ''),
            COALESCE(ta_perception, ''),
            COALESCE(memory_anchors_json, '[]'::json),
            COALESCE(experienced_events_json, '[]'::json),
            COALESCE(current_preoccupations_json, '[]'::json),
            COALESCE(memory_refreshed_at_user_turn, 0),
            updated_at
        FROM npc_states
        ON CONFLICT (id) DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_index("ix_user_npc_memories_npc_id", table_name="user_npc_memories")
    op.drop_index("ix_user_npc_memories_user_id", table_name="user_npc_memories")
    op.drop_table("user_npc_memories")

    op.drop_index("ix_user_npc_relationships_npc_id", table_name="user_npc_relationships")
    op.drop_index("ix_user_npc_relationships_user_id", table_name="user_npc_relationships")
    op.drop_table("user_npc_relationships")

    op.drop_index("ix_npc_social_edges_target_npc_id", table_name="npc_social_edges")
    op.drop_index("ix_npc_social_edges_source_npc_id", table_name="npc_social_edges")
    op.drop_table("npc_social_edges")

    op.drop_index("ix_npc_secret_layers_npc_id", table_name="npc_secret_layers")
    op.drop_table("npc_secret_layers")

    op.drop_index("ix_npcs_slug", table_name="npcs")
    op.drop_column("npcs", "version")
    op.drop_column("npcs", "asset_profile_json")
    op.drop_column("npcs", "visibility_boundary_json")
    op.drop_column("npcs", "availability_profile_json")
    op.drop_column("npcs", "topic_profile_json")
    op.drop_column("npcs", "visual_impression")
    op.drop_column("npcs", "social_presence")
    op.drop_column("npcs", "caring_style")
    op.drop_column("npcs", "plotline_recommendations_json")
    op.drop_column("npcs", "secret_profile_json")
    op.drop_column("npcs", "past_key_events_json")
    op.drop_column("npcs", "core_tag_profile_json")
    op.drop_column("npcs", "role_label")
    op.drop_column("npcs", "slug")

    op.drop_index("ix_feed_posts_author_npc_id", table_name="feed_posts")
    op.drop_column("feed_posts", "author_npc_id")

    op.drop_index("ix_conversation_messages_session_id", table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_npc_id", table_name="conversation_messages")
    op.drop_index("ix_conversation_messages_user_id", table_name="conversation_messages")
    op.drop_column("conversation_messages", "visible_to_npc")
    op.drop_column("conversation_messages", "media_payload_json")
    op.drop_column("conversation_messages", "session_id")
    op.drop_column("conversation_messages", "npc_id")
    op.drop_column("conversation_messages", "user_id")
