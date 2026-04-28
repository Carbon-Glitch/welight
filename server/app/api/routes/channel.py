from fastapi import APIRouter

from app.schemas.channel import ChannelGreetResponse, ChannelPostResponse, ChannelReactionRequest
from app.services.channel_service import greet_from_post, react_to_post, read_channel_posts

router = APIRouter(prefix="/channel", tags=["channel"])


@router.get("/posts", response_model=list[ChannelPostResponse])
def posts() -> list[ChannelPostResponse]:
    return read_channel_posts()


@router.post("/posts/{post_id}/reactions", response_model=ChannelPostResponse)
def react(post_id: str, payload: ChannelReactionRequest) -> ChannelPostResponse:
    return react_to_post(post_id, payload.emoji.strip())


@router.post("/posts/{post_id}/greet", response_model=ChannelGreetResponse)
async def greet(post_id: str) -> ChannelGreetResponse:
    return await greet_from_post(post_id)
