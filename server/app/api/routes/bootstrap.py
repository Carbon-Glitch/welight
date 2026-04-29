from fastapi import APIRouter

from app.services.chat_store import list_channel_posts, total_contacts_count, unlocked_contacts_count

router = APIRouter(tags=["bootstrap"])


@router.get("/bootstrap")
def bootstrap() -> dict:
    return {
        "product": "EgoSandbox",
        "tabs": [
            {"key": "chat", "label": "聊天"},
            {"key": "channel", "label": "动态"},
        ],
        "mvp_scope": {
            "contacts": total_contacts_count(),
            "unlocked_contacts": unlocked_contacts_count(),
            "channel_posts": len(list_channel_posts()),
            "reply_modes": ["NORMAL", "COLD", "BURST", "IGNORE", "PROACTIVE"],
        },
    }
