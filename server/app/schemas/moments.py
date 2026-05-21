from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class MomentPublishIntent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    surface_reason: str = Field(default="", description="表面发布理由。")
    display_goal: str = Field(default="", description="本条朋友圈展示的公共信号。")
    audience_signal: str = Field(default="public", description="public/self_record/relationship_signal。")
    relationship_signal: str = Field(default="", description="用户能感到的关系信号。")
    hidden_subtext: str = Field(default="", description="朋友圈背后的潜台词。")


class MomentEventPrep(BaseModel):
    model_config = ConfigDict(extra="ignore")

    event_type: str = Field(default="daily_life", description="事件类型。")
    event_summary: str = Field(default="", description="事件摘要。")
    why_this_happened: str = Field(default="", description="为什么这个 NPC 此刻可能经历或注意到这件事。")
    why_postable: str = Field(default="", description="为什么这件事适合公开发朋友圈。")
    posting_motivation: str = Field(default="", description="NPC 为什么会发这条朋友圈。")
    emotional_tone: str = Field(default="", description="情绪基调。")
    intended_audience: str = Field(default="public", description="可见范围或隐含受众。")
    content_mode: str = Field(default="record", description="record/share/interact/showcase/relationship_signal。")
    observable_details: list[str] = Field(default_factory=list, max_length=8, description="可公开写入文案或图片的细节。")
    self_presence_level: str = Field(default="none", description="none/partial/body/face/social，是否需要本人或人在场。")
    image_display_strategy: str = Field(default="", description="图片如何服务展示面，包括本人状态、生活证明、审美或关系信号。")
    image_count: int = Field(default=1, ge=0, le=6, description="建议图片数量。")
    image_narrative_roles: list[str] = Field(default_factory=list, max_length=6, description="图片叙事角色。")
    suggested_image_count: int = Field(default=1, ge=0, le=6, description="建议图片数量，兼容旧 prompt 字段。")
    suggested_publish_style: str = Field(default="", description="建议发布风格。")
    npc_publish_intent: MomentPublishIntent = Field(default_factory=MomentPublishIntent, description="发布意图。")


class MomentImageConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    index: int = Field(default=0, ge=0, le=5)
    image_type: str = Field(default="scene", description="scene/person/object/mixed 之一或相近语义。")
    role: str = Field(default="", description="图片角色，兼容旧字段。")
    narrative_purpose: str = Field(default="", description="这张图承担的叙事目的。")
    prompt_core: str = Field(default="", description="图片生成核心提示词。")
    prompt: str = Field(default="", description="图片生成提示词，兼容旧字段。")
    use_npc_avatar_reference: bool = Field(default=False, description="是否需要使用 NPC 头像参考。")
    use_avatar_reference: bool = Field(default=False, description="是否需要使用头像参考，兼容旧字段。")
    suggested_aspect_ratio: str = Field(default="1:1", description="建议比例。")
    aspect_ratio: str = Field(default="1:1", description="比例，兼容旧字段。")
    resolution: str = Field(default="1k", description="图片分辨率。")


class MomentTaskContent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    moment_copy: str = Field(default="", description="朋友圈正文。")
    text: str = Field(default="", description="朋友圈正文，兼容旧字段。")
    teaser: str = Field(default="", description="列表摘要。")
    location_hint: str = Field(default="", description="地点提示。")
    interaction_hook: str = Field(default="", description="后续聊天钩子。")
    images: list[MomentImageConfig] = Field(default_factory=list, max_length=6, description="图片配置。")


class MomentCandidateEvent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    event_id: str = Field(default="", description="候选事件唯一ID，例如 event_1")
    event_summary: str = Field(default="", description="具体发生了什么事情，40字以内")
    causal_reasoning: str = Field(default="", description="为什么这个 NPC 今天可能遇到或注意到这件事")
    involved_people: list[str] = Field(default_factory=list, description="公开可见的参与人物（可选）")
    place_hint: str = Field(default="", description="公开可见的地点或场域")
    friction_or_turn: str = Field(default="", description="事件里轻微的变化、意外或转折")
    observable_details: list[str] = Field(default_factory=list, description="能被拍到或写进朋友圈的公开细节")
    display_potential: str = Field(default="", description="这件事能展示什么公共信号")
    interaction_potential: str = Field(default="", description="别人看到后可能如何自然互动")
    relationship_echo: str = Field(default="", description="与用户关系的轻微回声（如果有）")
    plausibility_note: str = Field(default="", description="为什么符合 NPC 人设与最近记忆")


class MomentEventForgeResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    candidate_events: list[MomentCandidateEvent] = Field(default_factory=list, max_length=4, description="候选事件列表")

