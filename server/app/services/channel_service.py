from __future__ import annotations

from fastapi import HTTPException

from app.schemas.channel import ChannelGreetResponse, ChannelPostResponse
from app.services.chat_store import add_channel_reaction, agreet_contact_from_post, list_channel_posts


def read_channel_posts() -> list[ChannelPostResponse]:
    return list_channel_posts()


def react_to_post(post_id: str, emoji: str) -> ChannelPostResponse:
    post = add_channel_reaction(post_id, emoji)
    if not post:
        raise HTTPException(status_code=404, detail="Channel post not found.")
    return post


async def greet_from_post(post_id: str) -> ChannelGreetResponse:
    result = await agreet_contact_from_post(post_id)
    if not result:
        raise HTTPException(status_code=404, detail="Channel post not found.")

    post, contact, unlocked_now, welcome_message = result
    return ChannelGreetResponse(
        post=post,
        contact=contact,
        unlocked_now=unlocked_now,
        redirect_to=f"/chat/{contact.id}",
        welcome_message=welcome_message,
    )
