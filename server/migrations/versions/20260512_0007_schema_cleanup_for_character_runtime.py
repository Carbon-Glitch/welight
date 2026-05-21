"""cleanup legacy chat schema and align table names with character runtime

Revision ID: 20260512_0007
Revises: 20260511_0006
Create Date: 2026-05-12 12:00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260512_0007"
down_revision = "20260511_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.rename_table("feed_posts", "npc_feed_posts")
    op.execute("ALTER INDEX IF EXISTS ix_feed_posts_user_id RENAME TO ix_npc_feed_posts_user_id")
    op.execute("ALTER INDEX IF EXISTS ix_feed_posts_npc_id RENAME TO ix_npc_feed_posts_npc_id")
    op.execute("ALTER INDEX IF EXISTS ix_feed_posts_source RENAME TO ix_npc_feed_posts_source")
    op.execute("ALTER INDEX IF EXISTS ix_feed_posts_published_at RENAME TO ix_npc_feed_posts_published_at")
    op.execute("ALTER INDEX IF EXISTS ix_feed_posts_created_at RENAME TO ix_npc_feed_posts_created_at")
    op.execute("ALTER INDEX IF EXISTS ix_feed_posts_author_npc_id RENAME TO ix_npc_feed_posts_author_npc_id")

    op.create_table(
        "scheduled_npc_actions",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("npc_id", sa.String(length=64), nullable=False),
        sa.Column("action_type", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_scheduled_npc_actions_user_id", "scheduled_npc_actions", ["user_id"], unique=False)
    op.create_index("ix_scheduled_npc_actions_npc_id", "scheduled_npc_actions", ["npc_id"], unique=False)
    op.create_index("ix_scheduled_npc_actions_action_type", "scheduled_npc_actions", ["action_type"], unique=False)
    op.create_index("ix_scheduled_npc_actions_status", "scheduled_npc_actions", ["status"], unique=False)
    op.create_index("ix_scheduled_npc_actions_scheduled_for", "scheduled_npc_actions", ["scheduled_for"], unique=False)
    op.create_index("ix_scheduled_npc_actions_created_at", "scheduled_npc_actions", ["created_at"], unique=False)

    op.execute(
        """
        INSERT INTO scheduled_npc_actions (
            id, user_id, npc_id, action_type, payload_json, status, scheduled_for, delivered_at, created_at
        )
        SELECT
            id,
            'guest-local',
            npc_id,
            'proactive_message',
            jsonb_build_object('text', preview_text, 'trigger', trigger)::json,
            status,
            scheduled_for,
            delivered_at,
            created_at
        FROM scheduled_jobs
        """
    )
    op.execute(
        """
        INSERT INTO scheduled_npc_actions (
            id, user_id, npc_id, action_type, payload_json, status, scheduled_for, delivered_at, created_at
        )
        SELECT
            id,
            user_id,
            npc_id,
            'feed_post',
            (
                COALESCE(payload_json::jsonb, '{}'::jsonb) ||
                jsonb_build_object(
                    'source', source,
                    'visibility', visibility,
                    'unlock_npc_id', unlock_npc_id
                )
            )::json,
            status,
            scheduled_for,
            NULL,
            created_at
        FROM feed_queue
        """
    )

    op.drop_table("feed_queue")
    op.drop_table("scheduled_jobs")
    op.drop_table("npc_secret_levels")
    op.drop_table("npc_relationships")
    op.drop_table("npc_states")

    op.drop_index("ix_conversation_messages_conversation_id", table_name="conversation_messages")
    op.drop_column("conversation_messages", "conversation_id")
    op.drop_column("conversation_messages", "sender_id")
    op.drop_column("conversation_messages", "asset_id")
    op.drop_column("conversation_messages", "interaction_fit")
    op.drop_column("conversation_messages", "behavior_mode")
    op.drop_column("conversation_messages", "state_changes_json")

    op.drop_column("npcs", "appearance_vibe")
    op.drop_column("npcs", "core_secret")
    op.drop_column("npcs", "surface_motivation")
    op.drop_column("npcs", "social_game_default_strategy")
    op.drop_column("npcs", "social_game_push_pull_ratio")
    op.drop_column("npcs", "social_game_vulnerability_window")
    op.drop_column("npcs", "social_game_reward_threshold")
    op.drop_column("npcs", "target_user_profile")


def downgrade() -> None:
    op.add_column("npcs", sa.Column("target_user_profile", sa.String(length=32), nullable=False, server_default=""))
    op.add_column("npcs", sa.Column("social_game_reward_threshold", sa.Float(), nullable=False, server_default="0"))
    op.add_column("npcs", sa.Column("social_game_vulnerability_window", sa.Text(), nullable=False, server_default=""))
    op.add_column("npcs", sa.Column("social_game_push_pull_ratio", sa.Float(), nullable=False, server_default="0"))
    op.add_column("npcs", sa.Column("social_game_default_strategy", sa.String(length=32), nullable=False, server_default=""))
    op.add_column("npcs", sa.Column("surface_motivation", sa.Text(), nullable=False, server_default=""))
    op.add_column("npcs", sa.Column("core_secret", sa.Text(), nullable=False, server_default=""))
    op.add_column("npcs", sa.Column("appearance_vibe", sa.Text(), nullable=False, server_default=""))
    op.execute("UPDATE npcs SET appearance_vibe = visual_impression WHERE appearance_vibe = ''")
    op.execute("UPDATE npcs SET core_secret = COALESCE(secret_profile_json ->> 'core_secret', '') WHERE core_secret = ''")
    op.execute("UPDATE npcs SET surface_motivation = true_motivation WHERE surface_motivation = ''")

    op.add_column("conversation_messages", sa.Column("state_changes_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")))
    op.add_column("conversation_messages", sa.Column("behavior_mode", sa.String(length=16), nullable=False, server_default=""))
    op.add_column("conversation_messages", sa.Column("interaction_fit", sa.String(length=16), nullable=False, server_default=""))
    op.add_column("conversation_messages", sa.Column("asset_id", sa.String(length=128), nullable=False, server_default=""))
    op.add_column("conversation_messages", sa.Column("sender_id", sa.String(length=64), nullable=False, server_default=""))
    op.add_column("conversation_messages", sa.Column("conversation_id", sa.String(length=64), nullable=False, server_default=""))
    op.execute("UPDATE conversation_messages SET conversation_id = session_id WHERE conversation_id = ''")
    op.execute("UPDATE conversation_messages SET sender_id = CASE WHEN sender_type = 'npc' THEN npc_id ELSE '' END WHERE sender_id = ''")
    op.execute("UPDATE conversation_messages SET asset_id = COALESCE(metadata_json ->> 'asset_id', '') WHERE asset_id = ''")
    op.execute(
        "UPDATE conversation_messages SET state_changes_json = COALESCE((metadata_json -> 'state_changes')::json, '{}'::json)"
    )
    op.create_index("ix_conversation_messages_conversation_id", "conversation_messages", ["conversation_id"], unique=False)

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
        sa.Column("affinity", sa.Float(), nullable=False, server_default="0"),
        sa.Column("tension", sa.Float(), nullable=False, server_default="0"),
        sa.Column("mystery", sa.Float(), nullable=False, server_default="0"),
        sa.Column("memory_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("memory_user_facts_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("memory_relationship_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("memory_impression_tags_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("memory_updated_at", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("memory_refreshed_at_user_turn", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ta_perception", sa.Text(), nullable=False, server_default=""),
        sa.Column("experienced_events_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("memory_anchors_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("current_preoccupations_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("breakpoint_ended_by", sa.String(length=16), nullable=False, server_default=""),
        sa.Column("breakpoint_ending_context", sa.Text(), nullable=False, server_default=""),
        sa.Column("breakpoint_time_gap", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("unlocked_secrets_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_npc_states_user_id", "npc_states", ["user_id"], unique=False)
    op.create_index("ix_npc_states_npc_id", "npc_states", ["npc_id"], unique=False)
    op.execute(
        """
        INSERT INTO npc_states (
            id, user_id, npc_id, trust, value, availability, dopamine, cortisol, oxytocin, serotonin, fear_of_loss,
            relationship_stage, updated_at, affinity, tension, mystery, memory_summary, memory_user_facts_json,
            memory_relationship_note, memory_impression_tags_json, memory_updated_at, memory_refreshed_at_user_turn,
            ta_perception, experienced_events_json, memory_anchors_json, current_preoccupations_json,
            breakpoint_ended_by, breakpoint_ending_context, breakpoint_time_gap, unlocked_secrets_json, created_at
        )
        SELECT
            rel.id,
            rel.user_id,
            rel.npc_id,
            rel.trust,
            rel.affinity,
            0,
            rel.affinity,
            rel.tension,
            rel.affinity,
            0,
            rel.mystery,
            rel.relationship_stage_label,
            rel.updated_at,
            rel.affinity,
            rel.tension,
            rel.mystery,
            COALESCE(mem.memory_summary, ''),
            '[]'::json,
            rel.relationship_summary,
            '[]'::json,
            COALESCE(TO_CHAR(mem.updated_at AT TIME ZONE 'UTC', 'MM-DD HH24:MI'), ''),
            COALESCE(mem.refresh_source_turn, 0),
            COALESCE(mem.ta_perception, ''),
            COALESCE(mem.experienced_events_json, '[]'::json),
            COALESCE(mem.memory_anchors_json, '[]'::json),
            COALESCE(mem.current_preoccupations_json, '[]'::json),
            '',
            rel.last_breakpoint_summary,
            '',
            COALESCE(rel.unlocked_secret_ids_json, '[]'::json),
            rel.created_at
        FROM user_npc_relationships rel
        LEFT JOIN user_npc_memories mem
            ON mem.user_id = rel.user_id AND mem.npc_id = rel.npc_id
        """
    )

    op.create_table(
        "npc_secret_levels",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("npc_id", sa.String(length=64), nullable=False),
        sa.Column("dimension", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("shadow_hint", sa.Text(), nullable=False, server_default=""),
        sa.Column("full_secret", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_npc_secret_levels_npc_id", "npc_secret_levels", ["npc_id"], unique=False)
    op.execute(
        """
        INSERT INTO npc_secret_levels (id, npc_id, dimension, sort_order, shadow_hint, full_secret, created_at)
        SELECT id, npc_id, dimension, sort_order, shadow_hint, full_secret, created_at
        FROM npc_secret_layers
        """
    )

    op.create_table(
        "npc_relationships",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("source_npc_id", sa.String(length=64), nullable=False),
        sa.Column("target_npc_id", sa.String(length=64), nullable=False),
        sa.Column("relationship_type", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("shared_secret_hint", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_npc_relationships_source_npc_id", "npc_relationships", ["source_npc_id"], unique=False)
    op.create_index("ix_npc_relationships_target_npc_id", "npc_relationships", ["target_npc_id"], unique=False)
    op.execute(
        """
        INSERT INTO npc_relationships (id, source_npc_id, target_npc_id, relationship_type, summary, shared_secret_hint, created_at)
        SELECT id, source_npc_id, target_npc_id, relationship_type, public_summary, private_bias, created_at
        FROM npc_social_edges
        """
    )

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
    op.execute(
        """
        INSERT INTO scheduled_jobs (id, queue_name, job_name, npc_id, preview_text, trigger, payload_json, status, scheduled_for, delivered_at, created_at)
        SELECT
            id,
            '',
            'proactive_message_job',
            npc_id,
            COALESCE(payload_json ->> 'text', ''),
            COALESCE(payload_json ->> 'trigger', ''),
            payload_json,
            status,
            scheduled_for,
            delivered_at,
            created_at
        FROM scheduled_npc_actions
        WHERE action_type = 'proactive_message'
        """
    )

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
    op.execute(
        """
        INSERT INTO feed_queue (id, user_id, npc_id, source, visibility, unlock_npc_id, payload_json, scheduled_for, status, delivered_post_id, created_at)
        SELECT
            id,
            user_id,
            npc_id,
            COALESCE(payload_json ->> 'source', ''),
            COALESCE(payload_json ->> 'visibility', 'public'),
            COALESCE(payload_json ->> 'unlock_npc_id', ''),
            (COALESCE(payload_json::jsonb, '{}'::jsonb) - 'source' - 'visibility' - 'unlock_npc_id')::json,
            scheduled_for,
            status,
            '',
            created_at
        FROM scheduled_npc_actions
        WHERE action_type = 'feed_post'
        """
    )

    op.drop_table("scheduled_npc_actions")

    op.rename_table("npc_feed_posts", "feed_posts")
    op.execute("ALTER INDEX IF EXISTS ix_npc_feed_posts_user_id RENAME TO ix_feed_posts_user_id")
    op.execute("ALTER INDEX IF EXISTS ix_npc_feed_posts_npc_id RENAME TO ix_feed_posts_npc_id")
    op.execute("ALTER INDEX IF EXISTS ix_npc_feed_posts_source RENAME TO ix_feed_posts_source")
    op.execute("ALTER INDEX IF EXISTS ix_npc_feed_posts_published_at RENAME TO ix_feed_posts_published_at")
    op.execute("ALTER INDEX IF EXISTS ix_npc_feed_posts_created_at RENAME TO ix_feed_posts_created_at")
    op.execute("ALTER INDEX IF EXISTS ix_npc_feed_posts_author_npc_id RENAME TO ix_feed_posts_author_npc_id")
