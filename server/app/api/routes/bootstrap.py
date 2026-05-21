from fastapi import APIRouter

from app.services.character_runtime import list_channel_posts, list_contacts

router = APIRouter(tags=["bootstrap"])


@router.get("/bootstrap")
async def bootstrap() -> dict:
    contacts = await list_contacts()
    posts = await list_channel_posts()
    return {
        "product": "EgoSandbox",
        "chat_contract_version": "doubao-character-v2",
        "tabs": [
            {"key": "chat", "label": "聊天"},
            {"key": "channel", "label": "动态"},
        ],
        "capabilities": {
            "tool_calling": True,
            "structured_character_context": True,
            "context_cache": True,
        },
        "counts": {
            "contacts": len(contacts),
            "channel_posts": len(posts),
        },
    }
