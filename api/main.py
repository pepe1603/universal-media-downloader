"""Capa HTTP de la API «Descargar música».

Arrancar: ``UMD_API_KEY=... uvicorn --factory api.main:create_app``
"""

import os
import secrets
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel
from src.core.converter import AudioFormat
from src.core.playlist import extract_playlist_id, has_video_reference
from src.platforms.detector import PlatformDetector
from src.ui.validation import normalize_url

from api.service import ConversionFailed, DownloadFailed, fetch_song

API_VERSION = "1.0.0"
MAX_CONCURRENT_DOWNLOADS = 2
_MEDIA_TYPES = {AudioFormat.MP3: "audio/mpeg", AudioFormat.M4A: "audio/mp4"}


class DownloadRequest(BaseModel):
    """Cuerpo de ``POST /v1/download``."""

    url: str
    format: Literal["mp3", "m4a"] = "mp3"


def _valid_target(raw: str) -> tuple[str, str]:
    """Valida el enlace y devuelve (url, plataforma), o responde 422."""
    try:
        url = normalize_url(raw)
        info = PlatformDetector.detect(url) if url else None
        if info is None or not info.valid:
            raise HTTPException(422, "Enlace no válido o plataforma no soportada")
        if extract_playlist_id(url) and not has_video_reference(url):
            raise HTTPException(422, "No se admiten playlists: pega el enlace de una canción")
    except ValueError as error:  # urlparse con corchetes sin cerrar
        raise HTTPException(422, "Enlace no válido") from error
    return url, info.name


def create_app(api_key: str | None = None, data_dir: Path | None = None) -> FastAPI:
    """Construye la aplicación.

    Args:
        api_key: Clave exigida en ``X-API-Key``; por defecto ``UMD_API_KEY``.
        data_dir: Carpeta de las cookies; por defecto ``UMD_DATA`` o ``~/UniversalDownloader``.

    Returns:
        La aplicación FastAPI.

    Raises:
        RuntimeError: Si no hay clave configurada.
    """
    key = api_key or os.environ.get("UMD_API_KEY")
    if not key:
        raise RuntimeError("Falta la variable UMD_API_KEY")
    data = data_dir or Path(os.environ.get("UMD_DATA") or Path.home() / "UniversalDownloader")
    slots = threading.BoundedSemaphore(MAX_CONCURRENT_DOWNLOADS)
    key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
    app = FastAPI(title="UMD — Descargar música", version=API_VERSION)

    def require_key(sent: str | None = Depends(key_header)) -> None:
        # Starlette decodifica las cabeceras como latin-1; comparar bytes admite cualquier carácter.
        if not secrets.compare_digest((sent or "").encode("latin-1"), key.encode()):
            raise HTTPException(401, "Clave no válida")

    @app.exception_handler(RequestValidationError)
    def invalid_body(request: Request, error: RequestValidationError) -> JSONResponse:
        detail = "Petición no válida: envía «url» y, si quieres, «format» (mp3 o m4a)"
        return JSONResponse({"detail": detail}, status_code=422)

    @app.get("/v1/health", summary="Estado del servicio")
    def health() -> dict[str, str | bool]:
        """Indica si la API responde y si encuentra FFmpeg."""
        return {"status": "ok", "ffmpeg": shutil.which("ffmpeg") is not None}

    @app.post("/v1/download", summary="Descargar una canción", dependencies=[Depends(require_key)])
    def download(body: DownloadRequest) -> Response:
        """Devuelve el audio con etiquetas y portada. El servidor no lo conserva."""
        url, platform = _valid_target(body.url)
        if shutil.which("ffmpeg") is None:
            raise HTTPException(503, "FFmpeg no está instalado en el servidor")
        if not slots.acquire(blocking=False):
            raise HTTPException(429, "Servidor ocupado: espera a que termine otra descarga")
        audio_format = AudioFormat(body.format)
        try:
            with tempfile.TemporaryDirectory(prefix="umd-api-") as workdir:
                path = fetch_song(url, platform, audio_format, Path(workdir), data)
                content, name = path.read_bytes(), path.name
        except DownloadFailed as error:
            raise HTTPException(502, str(error)) from error
        except ConversionFailed as error:
            raise HTTPException(500, str(error)) from error
        finally:
            slots.release()
        # `name` es ASCII y sin comillas: el núcleo usa `restrictfilenames`.
        headers = {"Content-Disposition": f'attachment; filename="{name}"'}
        return Response(content, media_type=_MEDIA_TYPES[audio_format], headers=headers)

    return app
