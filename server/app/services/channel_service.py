from __future__ import annotations

from app.schemas.channel import ChannelGreetResponse, ChannelPostCreateRequest, ChannelPostResponse
from app.services.character_runtime import add_comment_to_channel_post, greet_from_channel_post, react_to_channel_post
from app.services.channel_feed_service import list_channel_feed
from app.services.channel_user_post_service import create_user_channel_post, list_user_channel_posts


async def read_channel_posts() -> list[ChannelPostResponse]:
    return await list_channel_feed()


def read_runtime_channel_posts() -> list[ChannelPostResponse]:
    return []


async def create_user_post(payload: ChannelPostCreateRequest) -> ChannelPostResponse:
    return await create_user_channel_post(payload)


async def list_user_posts() -> list[ChannelPostResponse]:
    return await list_user_channel_posts()


async def react_to_post(post_id: str, emoji: str) -> ChannelPostResponse:
    return await react_to_channel_post(post_id, emoji)


async def comment_on_post(post_id: str, content: str, reply_to_comment_id: str = "") -> ChannelPostResponse:
    return await add_comment_to_channel_post(post_id, content, reply_to_comment_id=reply_to_comment_id)


async def greet_from_post(post_id: str) -> ChannelGreetResponse:
    return await greet_from_channel_post(post_id)
