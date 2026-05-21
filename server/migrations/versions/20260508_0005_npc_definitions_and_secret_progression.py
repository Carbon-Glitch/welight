"""add npc definitions and secret progression fields

Revision ID: 20260508_0005
Revises: 20260508_0004
Create Date: 2026-05-08 01:10:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260508_0005"
down_revision = "20260508_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("npc_states", sa.Column("unlocked_secrets_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")))
    op.add_column("npc_states", sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))

    op.create_table(
        "npcs",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("age", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("occupation", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("public_identity", sa.Text(), nullable=False, server_default=""),
        sa.Column("appearance_vibe", sa.Text(), nullable=False, server_default=""),
        sa.Column("background_story", sa.Text(), nullable=False, server_default=""),
        sa.Column("core_secret", sa.Text(), nullable=False, server_default=""),
        sa.Column("surface_motivation", sa.Text(), nullable=False, server_default=""),
        sa.Column("true_motivation", sa.Text(), nullable=False, server_default=""),
        sa.Column("inner_conflict", sa.Text(), nullable=False, server_default=""),
        sa.Column("interaction_style", sa.Text(), nullable=False, server_default=""),
        sa.Column("social_game_default_strategy", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("social_game_push_pull_ratio", sa.Float(), nullable=False, server_default="0"),
        sa.Column("social_game_vulnerability_window", sa.Text(), nullable=False, server_default=""),
        sa.Column("social_game_reward_threshold", sa.Float(), nullable=False, server_default="0"),
        sa.Column("target_user_profile", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_npcs_name", "npcs", ["name"], unique=False)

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


def downgrade() -> None:
    op.drop_index("ix_npc_relationships_target_npc_id", table_name="npc_relationships")
    op.drop_index("ix_npc_relationships_source_npc_id", table_name="npc_relationships")
    op.drop_table("npc_relationships")

    op.drop_index("ix_npc_secret_levels_npc_id", table_name="npc_secret_levels")
    op.drop_table("npc_secret_levels")

    op.drop_index("ix_npcs_name", table_name="npcs")
    op.drop_table("npcs")

    op.drop_column("npc_states", "created_at")
    op.drop_column("npc_states", "unlocked_secrets_json")
