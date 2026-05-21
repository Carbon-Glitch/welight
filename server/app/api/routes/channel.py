from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.schemas.channel import (
    ChannelCommentRequest,
    ChannelGreetResponse,
    ChannelPostCreateRequest,
    ChannelPostResponse,
    ChannelReactionRequest,
    MomentTaskRequest,
    MomentTaskResponse,
)
from app.services.errors import ServiceError
from app.services.channel_service import (
    comment_on_post,
    create_user_post,
    greet_from_post,
    list_user_posts,
    react_to_post,
    read_channel_posts,
    read_runtime_channel_posts,
)
from app.services.channel_feed_service import schedule_moment_task
from app.services.feed_media_service import resolve_feed_media_path

router = APIRouter(prefix="/channel", tags=["channel"])


@router.get("/posts/mine", response_model=list[ChannelPostResponse])
async def my_posts() -> list[ChannelPostResponse]:
    return await list_user_posts()


@router.get("/media/{post_id}/{index}")
async def feed_media(post_id: str, index: int) -> FileResponse:
    resolved = resolve_feed_media_path(post_id, index)
    if resolved is None:
        raise HTTPException(status_code=404, detail="图片不存在")
    file_path, content_type = resolved
    return FileResponse(path=file_path, media_type=content_type, filename=file_path.name)


@router.post("/posts", response_model=ChannelPostResponse)
async def create_post(payload: ChannelPostCreateRequest) -> ChannelPostResponse:
    try:
        return await create_user_post(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.get("/posts", response_model=list[ChannelPostResponse])
async def posts() -> list[ChannelPostResponse]:
    return await read_channel_posts()


@router.get("/feed", response_model=list[ChannelPostResponse])
async def feed() -> list[ChannelPostResponse]:
    return await read_channel_posts()


@router.get("/posts/runtime", response_model=list[ChannelPostResponse])
def runtime_posts() -> list[ChannelPostResponse]:
    return read_runtime_channel_posts()


@router.post("/posts/{post_id}/reactions", response_model=ChannelPostResponse)
async def react(post_id: str, payload: ChannelReactionRequest) -> ChannelPostResponse:
    try:
        return await react_to_post(post_id, payload.emoji.strip())
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("/posts/{post_id}/comments", response_model=ChannelPostResponse)
async def add_comment(post_id: str, payload: ChannelCommentRequest) -> ChannelPostResponse:
    try:
        return await comment_on_post(post_id, payload.content.strip(), payload.reply_to_comment_id or "")
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("/posts/{post_id}/greet", response_model=ChannelGreetResponse)
async def greet(post_id: str) -> ChannelGreetResponse:
    try:
        return await greet_from_post(post_id)
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("/moment-tasks", response_model=MomentTaskResponse)
async def create_moment_task(payload: MomentTaskRequest) -> MomentTaskResponse:
    try:
        task_id = await schedule_moment_task(
            npc_id=payload.npc_id,
            source=payload.source,
            trigger_event=payload.trigger_event,
            posting_goal=payload.posting_goal,
            content_background=payload.content_background,
            publish_window_minutes=payload.publish_window_minutes,
            priority=payload.priority,
            cooldown_key=payload.cooldown_key,
            optional_background=payload.optional_background,
        )
        return MomentTaskResponse(task_id=task_id, scheduled=bool(task_id))
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


def _to_http_exception(error: ServiceError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.detail)
