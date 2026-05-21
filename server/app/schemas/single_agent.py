from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SingleAgentTurnItem(BaseModel):
    """Single agent 模式中，NPC 回复计划里的一个时间线气泡。"""

    model_config = ConfigDict(populate_by_name=True)

    class_: Literal["text", "image", "red_packet", "sticker", "moment"] = Field(
        alias="class",
        description="本条时间线类型。text=文字，image=图片，red_packet=红包，sticker=表情包，moment=后台朋友圈触发器。",
    )
    text: str | None = Field(
        default=None,
        description="class=text 时必填，其他类型必须为 null。",
    )
    caption: str | None = Field(
        default=None,
        description="class=image 时图片前的自然配文；不需要配文填空字符串，非图片必须为 null。",
    )
    image_prompt: str | None = Field(
        default=None,
        description="class=image 时给图片生成模型的具体画面描述，非图片必须为 null。",
    )
    image_style: str | None = Field(
        default=None,
        description="class=image 时的图片风格标签，如 candid_phone/night_drive/desk_scene，非图片必须为 null。",
    )
    amount: float | None = Field(
        default=None,
        description="class=red_packet 时红包金额，大于 0 且不超过 200，非红包必须为 null。",
    )
    blessing: str | None = Field(
        default=None,
        description="class=red_packet 时红包祝福语，非红包必须为 null。",
    )
    sticker_query: str | None = Field(
        default=None,
        description="class=sticker 时用于检索本地表情包的关键词，非表情包必须为 null。",
    )
    sticker_tone: str | None = Field(
        default=None,
        description="class=sticker 时的语气标签，如 teasing/speechless/comfort/laugh，非表情包必须为 null。",
    )
    moment_hint: str | None = Field(
        default=None,
        description="class=moment 时填写一句极短朋友圈方向提示；其他类型必须为 null。",
    )
    delay_ms: int = Field(
        description="发送本条气泡前的延迟毫秒数。",
        ge=0,
        le=15000,
    )


class SingleAgentTurnPlan(BaseModel):
    """Single agent 模式中，NPC 一轮回复的完整结构化计划。"""

    model_config = ConfigDict(populate_by_name=True)

    items: list[SingleAgentTurnItem] = Field(
        min_length=1,
        max_length=5,
        description="NPC 本轮回复计划的时间线数组，按顺序执行。",
    )
    reply_mode: Literal["short", "multi_bubble", "long_text", "silent_then_followup"] | None = Field(
        default=None,
        description="回复模式策略。",
    )
    tone_hint: str | None = Field(
        default=None,
        description="语气风格提示。",
    )
    memory_hint: str | None = Field(
        default=None,
        description="记忆相关提示。",
    )
    safety_note: str | None = Field(
        default=None,
        description="安全审查备注。",
    )


class SendChatTextPart(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: Literal["text"]
    text: str
    delay_ms: int = Field(default=0, ge=0, le=15000)

    @field_validator("text")
    @classmethod
    def _text_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("text cannot be blank")
        return value


class SendChatStickerPart(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: Literal["sticker"]
    sticker_intent: str
    caption: str = ""
    delay_ms: int = Field(default=0, ge=0, le=15000)

    @field_validator("sticker_intent")
    @classmethod
    def _intent_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("sticker_intent cannot be blank")
        return value


class SendChatImagePart(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: Literal["image"]
    image_intent: str
    caption: str = ""
    delay_ms: int = Field(default=0, ge=0, le=15000)

    @field_validator("image_intent")
    @classmethod
    def _intent_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("image_intent cannot be blank")
        return value


class SendChatRedPacketPart(BaseModel):
    model_config = ConfigDict(extra="ignore")

    type: Literal["red_packet"]
    amount: float = Field(gt=0, le=200)
    blessing: str
    delay_ms: int = Field(default=0, ge=0, le=15000)

    @field_validator("blessing")
    @classmethod
    def _blessing_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("blessing cannot be blank")
        return value


SendChatContentPart = Annotated[
    Union[SendChatTextPart, SendChatStickerPart, SendChatImagePart, SendChatRedPacketPart],
    Field(discriminator="type"),
]


class SendChatDelivery(BaseModel):
    model_config = ConfigDict(extra="ignore")

    mode: Literal["immediate", "delayed"] = "immediate"
    delay_seconds: int = Field(default=0, ge=0, le=86400)
    reason: str = ""


class SendChatMessageArgs(BaseModel):
    """OpenRouter DeepSeek V4 Flash 的强制聊天 tool 入参。"""

    model_config = ConfigDict(extra="ignore")

    content_parts: list[SendChatContentPart] = Field(min_length=1, max_length=5)
    delivery: SendChatDelivery = Field(default_factory=SendChatDelivery)
    intent: str = ""
    tone: str = ""
    state_delta_hint: str = ""


class SearchMomentsArgs(BaseModel):
    """OpenRouter DeepSeek V4 Flash 的朋友圈查询 tool 入参。"""

    model_config = ConfigDict(extra="ignore")

    query: str = ""
    scope: Literal["user", "npc", "visible_contacts", "all_visible"] = "all_visible"
    limit: int = Field(default=5, ge=1, le=10)
    reason: str = ""


class CreateMomentPostTaskArgs(BaseModel):
    """OpenRouter DeepSeek V4 Flash 的朋友圈发布任务 tool 入参。"""

    model_config = ConfigDict(extra="ignore")

    topic: str
    copy_intent: str = ""
    media_intent: str = ""
    publish_timing: Literal["now", "delayed", "background"] = "delayed"
    reason: str = ""

    @field_validator("topic")
    @classmethod
    def _topic_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("topic cannot be blank")
        return value


class SendLongEssayArgs(BaseModel):
    """OpenRouter DeepSeek V4 Flash 的长文/小作文 tool 入参。"""

    model_config = ConfigDict(extra="ignore")

    text: str
    emotional_trigger: str = ""
    delay_ms: int = Field(default=0, ge=0, le=15000)

    @field_validator("text")
    @classmethod
    def _text_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("text cannot be blank")
        return value
