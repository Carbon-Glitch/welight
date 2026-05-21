from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    client_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    nickname: Mapped[str] = mapped_column(String(64), default="")
    gender: Mapped[str] = mapped_column(String(16), default="")
    red_packet_balance: Mapped[float] = mapped_column(Float, default=888888.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    npc_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    session_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    sender_type: Mapped[str] = mapped_column(String(16))
    content_type: Mapped[str] = mapped_column(String(32), default="text")
    text: Mapped[str] = mapped_column(Text, default="")
    media_payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    visible_to_npc: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(32), default="sent")
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class ScheduledNpcActionRecord(Base):
    __tablename__ = "scheduled_npc_actions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    npc_id: Mapped[str] = mapped_column(String(64), index=True)
    action_type: Mapped[str] = mapped_column(String(32), index=True, default="")
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class RecommendationLogRecord(Base):
    __tablename__ = "recommendation_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    npc_id: Mapped[str] = mapped_column(String(64), index=True)
    source: Mapped[str] = mapped_column(String(32), index=True, default="")
    strategy: Mapped[str] = mapped_column(String(32), default="")
    user_profile_json: Mapped[dict] = mapped_column(JSON, default=dict)
    decision_json: Mapped[dict] = mapped_column(JSON, default=dict)
    feedback_status: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class ShakeLogRecord(Base):
    __tablename__ = "shake_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    npc_id: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(16), index=True, default="")
    strategy: Mapped[str] = mapped_column(String(32), default="")
    greeted: Mapped[bool] = mapped_column(default=False)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    greeted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class AnalyticsEventRecord(Base):
    __tablename__ = "analytics_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    npc_id: Mapped[str] = mapped_column(String(64), index=True, default="")
    session_id: Mapped[str] = mapped_column(String(64), index=True, default="")
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class NpcFeedPostRecord(Base):
    __tablename__ = "npc_feed_posts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    npc_id: Mapped[str] = mapped_column(String(64), index=True)
    author_npc_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    source: Mapped[str] = mapped_column(String(32), index=True, default="")
    visibility: Mapped[str] = mapped_column(String(16), default="public")
    emotion: Mapped[str] = mapped_column(String(16), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    content_type: Mapped[str] = mapped_column(String(32), default="text")
    teaser: Mapped[str] = mapped_column(String(255), default="")
    asset_emoji: Mapped[str] = mapped_column(String(16), default="")
    asset_label: Mapped[str] = mapped_column(String(64), default="")
    asset_tone: Mapped[str] = mapped_column(String(32), default="")
    image_url: Mapped[str] = mapped_column(Text, default="")
    image_prompt: Mapped[str] = mapped_column(Text, default="")
    unlock_npc_id: Mapped[str] = mapped_column(String(64), default="")
    reactions_json: Mapped[list] = mapped_column(JSON, default=list)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class NpcDefinitionRecord(Base):
    __tablename__ = "npcs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    slug: Mapped[str] = mapped_column(String(128), default="", unique=True, index=True)
    name: Mapped[str] = mapped_column(String(64), index=True)
    age: Mapped[int] = mapped_column(Integer, default=0)
    gender: Mapped[str] = mapped_column(String(16), default="")
    occupation: Mapped[str] = mapped_column(String(128), default="")
    role_label: Mapped[str] = mapped_column(String(128), default="")
    core_tag_profile_json: Mapped[dict] = mapped_column(JSON, default=dict)
    public_identity: Mapped[str] = mapped_column(Text, default="")
    background_story: Mapped[str] = mapped_column(Text, default="")
    past_key_events_json: Mapped[list] = mapped_column(JSON, default=list)
    secret_profile_json: Mapped[dict] = mapped_column(JSON, default=dict)
    true_motivation: Mapped[str] = mapped_column(Text, default="")
    inner_conflict: Mapped[str] = mapped_column(Text, default="")
    plotline_recommendations_json: Mapped[list] = mapped_column(JSON, default=list)
    interaction_style: Mapped[str] = mapped_column(Text, default="")
    caring_style: Mapped[str] = mapped_column(Text, default="")
    social_presence: Mapped[str] = mapped_column(Text, default="")
    visual_impression: Mapped[str] = mapped_column(Text, default="")
    topic_profile_json: Mapped[dict] = mapped_column(JSON, default=dict)
    availability_profile_json: Mapped[dict] = mapped_column(JSON, default=dict)
    avatar_url: Mapped[str] = mapped_column(Text, default="")
    starter_message: Mapped[str] = mapped_column(Text, default="")
    image_tone: Mapped[str] = mapped_column(String(64), default="")
    life_scene_tags: Mapped[list] = mapped_column(JSON, default=list)
    photo_motifs: Mapped[list] = mapped_column(JSON, default=list)
    asset_profile_json: Mapped[dict] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class NpcSecretLayerRecord(Base):
    __tablename__ = "npc_secret_layers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    npc_id: Mapped[str] = mapped_column(String(64), index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    dimension: Mapped[str] = mapped_column(String(64), default="")
    shadow_hint: Mapped[str] = mapped_column(Text, default="")
    full_secret: Mapped[str] = mapped_column(Text, default="")
    unlock_rule_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NpcSocialEdgeRecord(Base):
    __tablename__ = "npc_social_edges"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_npc_id: Mapped[str] = mapped_column(String(64), index=True)
    target_npc_id: Mapped[str] = mapped_column(String(64), index=True)
    relationship_type: Mapped[str] = mapped_column(String(32), default="")
    public_summary: Mapped[str] = mapped_column(Text, default="")
    private_bias: Mapped[str] = mapped_column(Text, default="")
    visibility_level: Mapped[str] = mapped_column(String(16), default="public")
    shared_context_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class UserNpcRelationshipRecord(Base):
    __tablename__ = "user_npc_relationships"

    id: Mapped[str] = mapped_column(String(96), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    npc_id: Mapped[str] = mapped_column(String(64), index=True)
    relationship_stage_code: Mapped[str] = mapped_column(String(32), default="")
    relationship_stage_label: Mapped[str] = mapped_column(String(128), default="")
    trust: Mapped[float] = mapped_column(Float, default=0.0)
    affinity: Mapped[float] = mapped_column(Float, default=0.0)
    tension: Mapped[float] = mapped_column(Float, default=0.0)
    mystery: Mapped[float] = mapped_column(Float, default=0.0)
    relationship_summary: Mapped[str] = mapped_column(Text, default="")
    last_breakpoint_summary: Mapped[str] = mapped_column(Text, default="")
    last_breakpoint_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_visible_status: Mapped[str] = mapped_column(String(128), default="")
    unlocked_secret_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class RedPacketClaimRecord(Base):
    __tablename__ = "red_packet_claims"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    message_id: Mapped[str] = mapped_column(String(64), index=True, default="")
    sender_type: Mapped[str] = mapped_column(String(16), default="")
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    blessing: Mapped[str] = mapped_column(String(255), default="")
    status: Mapped[str] = mapped_column(String(16), default="unclaimed", index=True)
    claimed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SocialEventRecord(Base):
    __tablename__ = "social_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(32), default="")
    actor_id: Mapped[str] = mapped_column(String(64), default="")
    target_npc_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    source_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class TopicAnchorRecord(Base):
    __tablename__ = "topic_anchors"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    npc_id: Mapped[str] = mapped_column(String(64), index=True)
    source_post_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    owner_id: Mapped[str] = mapped_column(String(64), default="")
    title: Mapped[str] = mapped_column(String(255), default="")
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    freshness_score: Mapped[float] = mapped_column(Float, default=0.0)
    intimacy_weight: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )


class UserNpcMemoryRecord(Base):
    __tablename__ = "user_npc_memories"

    id: Mapped[str] = mapped_column(String(96), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    npc_id: Mapped[str] = mapped_column(String(64), index=True)
    memory_summary: Mapped[str] = mapped_column(Text, default="")
    ta_perception: Mapped[str] = mapped_column(Text, default="")
    memory_entries_json: Mapped[list] = mapped_column(JSON, default=list)
    refresh_source_turn: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
