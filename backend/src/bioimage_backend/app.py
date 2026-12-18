"""BioImage HTTP API.

Run with:  uv run uvicorn bioimage_backend.app:app --reload
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import bioimage_engine
from bioimage_engine.display import display_window, encode_png, to_display_uint8
from bioimage_engine.io import ImageLoadError
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from .storage import ImageNotFound, ImageStore

DEFAULT_WORKSPACE = Path(os.environ.get("BIOIMAGE_WORKSPACE", "workspace"))
DEFAULT_MAX_UPLOAD_MB = int(os.environ.get("BIOIMAGE_MAX_UPLOAD_MB", "200"))


def create_app(workspace: Path = DEFAULT_WORKSPACE,
               max_upload_mb: int = DEFAULT_MAX_UPLOAD_MB) -> FastAPI:
    app = FastAPI(title="BioImage API", version=bioimage_engine.__version__)
    store = ImageStore(workspace)
    max_bytes = max_upload_mb * 1024 * 1024

    # The Vite dev server proxies /api, but allow direct access from it too.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def get_or_404(image_id: str):
        try:
            return store.image(image_id)
        except ImageNotFound:
            raise HTTPException(404, "Image not found.") from None

    @app.get("/api/health")
    def health():
        return {"status": "ok", "engine_version": bioimage_engine.__version__}

    @app.post("/api/images", status_code=201)
    async def upload_image(request: Request, file: UploadFile = File(...)):
        length = request.headers.get("content-length")
        if length and int(length) > max_bytes + 1024 * 1024:
            raise HTTPException(413, f"File is larger than the {max_upload_mb} MB limit.")
        data = await file.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise HTTPException(413, f"File is larger than the {max_upload_mb} MB limit.")
        try:
            return store.add(data, file.filename or "image")
        except ImageLoadError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.get("/api/images")
    def list_images():
        return store.list()

    @app.get("/api/images/{image_id}")
    def get_image(image_id: str):
        try:
            return store.record(image_id)
        except ImageNotFound:
            raise HTTPException(404, "Image not found.") from None

    @app.delete("/api/images/{image_id}", status_code=204)
    def delete_image(image_id: str):
        try:
            store.delete(image_id)
        except ImageNotFound:
            raise HTTPException(404, "Image not found.") from None
        return Response(status_code=204)

    @app.get("/api/images/{image_id}/display.png")
    def display_png(
        image_id: str,
        channel: int = Query(0, ge=0),
        z: int = Query(0, ge=0),
        t: int = Query(0, ge=0),
        mode: Literal["percentile", "full-range", "dtype-range"] = "percentile",
        low_percentile: float = Query(0.5, ge=0, le=100),
        high_percentile: float = Query(99.5, ge=0, le=100),
    ):
        image = get_or_404(image_id)
        try:
            plane = image.plane(channel=channel, z=z, t=t)
            window = display_window(plane, mode, low_percentile, high_percentile)
        except (IndexError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from None
        png = encode_png(to_display_uint8(plane, window))
        return Response(
            png,
            media_type="image/png",
            headers={
                # The window is reported so the UI can show which intensities are displayed.
                "X-Display-Low": repr(window.low),
                "X-Display-High": repr(window.high),
                "Access-Control-Expose-Headers": "X-Display-Low, X-Display-High",
                "Cache-Control": "no-cache",
            },
        )

    return app


app = create_app()
