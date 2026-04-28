from pydantic import BaseModel


class DependencyStatus(BaseModel):
    ok: bool
    detail: str


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    dependencies: dict[str, DependencyStatus]
