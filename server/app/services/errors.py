from __future__ import annotations


class ServiceError(Exception):
    def __init__(self, *, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class NotFoundError(ServiceError):
    def __init__(self, detail: str) -> None:
        super().__init__(status_code=404, detail=detail)


class ConflictError(ServiceError):
    def __init__(self, detail: str) -> None:
        super().__init__(status_code=409, detail=detail)
