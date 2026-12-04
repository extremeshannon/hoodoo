"""Agent-facing errors. The body matches the Forge Monitor contract."""

from __future__ import annotations

from fastapi.responses import JSONResponse


class ForgeReject(Exception):
    def __init__(self, status: int, code: str, message: str, retry_after_s: int | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retry_after_s = retry_after_s


def forge_error_response(_request, exc: ForgeReject) -> JSONResponse:
    error: dict = {"code": exc.code, "message": exc.message}
    headers: dict[str, str] = {}
    if exc.retry_after_s is not None:
        error["retry_after_s"] = exc.retry_after_s
        headers["Retry-After"] = str(exc.retry_after_s)
    return JSONResponse({"error": error}, status_code=exc.status, headers=headers)
