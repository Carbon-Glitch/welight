from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.router import api_router
from app.core.config import get_settings
from app.core.db import close_db, init_db
from app.core.queue import close_queue, init_queue
from app.core.redis_client import close_redis, init_redis
from app.services.character_runtime import ensure_character_runtime_seed

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    init_redis()
    await ensure_character_runtime_seed()

    try:
        await init_queue()
    except Exception:
        if settings.infra_required:
            raise
    try:
        yield
    finally:
        await close_queue()
        await close_redis()
        await close_db()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Backend skeleton for the EgoSandbox Web MVP.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_web_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_prefix)

sticker_asset_dir = Path(__file__).resolve().parents[2] / "表情包"
if sticker_asset_dir.exists():
    app.mount("/stickers", StaticFiles(directory=str(sticker_asset_dir)), name="stickers")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8002,
        reload=True,
    )
