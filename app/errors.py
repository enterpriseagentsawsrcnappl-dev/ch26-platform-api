"""One error envelope for every failure: {"code", "message", "details"}."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """A failure the API reports to the caller. The message is safe to show; it never holds secrets."""

    def __init__(self, status_code: int, code: str, message: str, details: dict[str, Any] | None = None,
                 headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.details = details
        self.headers = headers


def error_body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {"code": code, "message": message, "details": details}
