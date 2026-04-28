from fastapi import APIRouter

from app.services.chat_store import total_contacts_count, unlocked_contacts_count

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
            "channel_posts": 4,
            "reply_modes": ["NORMAL", "COLD", "BURST", "IGNORE", "PROACTIVE"],
        },
    }
