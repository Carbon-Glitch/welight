from fastapi import APIRouter

from app.core.db import ping_db
from app.core.queue import ping_queue
from app.core.redis_client import ping_redis
from app.schemas.health import DependencyStatus, HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def healthcheck() -> HealthResponse:
    db_ok = await ping_db()
    redis_ok = await ping_redis()
    queue_ok = await ping_queue()
    overall_ok = db_ok and redis_ok and queue_ok

    return HealthResponse(
        status="ok" if overall_ok else "degraded",
        service="egosandbox-server",
        version="0.1.0",
        dependencies={
            "postgres": DependencyStatus(
                ok=db_ok,
                detail="connected" if db_ok else "connection failed",
            ),
            "redis": DependencyStatus(
                ok=redis_ok,
                detail="connected" if redis_ok else "connection failed",
            ),
            "queue": DependencyStatus(
                ok=queue_ok,
                detail="worker pool reachable" if queue_ok else "pool unavailable",
            ),
        },
    )
