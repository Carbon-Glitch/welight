from fastapi import APIRouter

from app.api.routes.admin import router as admin_router
from app.api.routes.analytics import router as analytics_router
from app.api.routes.bootstrap import router as bootstrap_router
from app.api.routes.channel import router as channel_router
from app.api.routes.chat import router as chat_router
from app.api.routes.health import router as health_router
from app.api.routes.initiative import router as initiative_router
from app.api.routes.npc import router as npc_router
from app.api.routes.model_config import router as model_config_router
from app.api.routes.shake import router as shake_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(admin_router, prefix="/api")
api_router.include_router(analytics_router, prefix="/api")
api_router.include_router(bootstrap_router, prefix="/api")
api_router.include_router(channel_router, prefix="/api")
api_router.include_router(chat_router, prefix="/api")
api_router.include_router(initiative_router, prefix="/api")
api_router.include_router(model_config_router, prefix="/api")
api_router.include_router(npc_router, prefix="/api")
api_router.include_router(shake_router, prefix="/api")
