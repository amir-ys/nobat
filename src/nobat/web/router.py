"""Serve the dependency-free frontend from the API origin.

Keeping the page and its assets in the FastAPI process means local runs,
Docker, and the single-service Vercel deployment all expose the same routes:
``/`` for booking, ``/static/...`` for assets, and the existing API/docs
paths unchanged.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

STATIC_DIR = Path(__file__).parent / "static"
INDEX_FILE = STATIC_DIR / "index.html"

# The frontend loads no third-party scripts or images.  The only external
# resource is the Vazirmatn font from Google Fonts, so the CSP allows that
# stylesheet/font origin explicitly and keeps everything else same-origin.
FRONTEND_HEADERS = {
    "Cache-Control": "no-cache",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'; "
        "img-src 'self' data:; "
        "object-src 'none'; "
        "script-src 'self'; "
        "style-src 'self' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com"
    ),
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}


class FrontendStaticFiles(StaticFiles):
    """Static files with the frontend's cache and security headers."""

    async def get_response(self, path: str, scope: Scope) -> FileResponse:
        response = await super().get_response(path, scope)
        response.headers.update(FRONTEND_HEADERS)
        return response


def register_frontend(app: FastAPI) -> None:
    """Attach the booking page and static assets to ``app``."""

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(INDEX_FILE, headers=FRONTEND_HEADERS)

    app.mount(
        "/static",
        FrontendStaticFiles(directory=STATIC_DIR),
        name="static",
    )
