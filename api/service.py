"""Descarga de una sola canción para la API, reutilizando el núcleo de UMD."""

import logging
from pathlib import Path
from typing import Any

from rich.console import Console
from src.core.converter import AudioConverter, AudioFormat
from src.core.downloader import MediaDownloader, Quality
from src.core.metadata import AudioMetadata, MetadataHandler, single_album
from src.storage.database import Database
from yt_dlp.utils import match_filter_func

MAX_DURATION_SECONDS = 1800
_SECONDS_PER_MINUTE = 60
_ATTEMPTS_ON_403 = 2

logger = logging.getLogger(__name__)


class DownloadFailed(Exception):
    """No se pudo descargar la canción."""


class ConversionFailed(Exception):
    """No se pudo convertir el audio al formato pedido."""


class ApiDownloader(MediaDownloader):
    """Descargador con los límites de la API."""

    def _get_ydl_opts(
        self,
        quality: Quality,
        output_path: Path,
        platform: str,
        download_thumbnail: bool = False,
    ) -> dict[str, Any]:
        """Opciones del núcleo más: un solo elemento, duración máxima y portada JPEG."""
        opts = super()._get_ydl_opts(quality, output_path, platform, download_thumbnail)
        opts["playlistend"] = 1
        opts["color"] = "never"  # sin códigos ANSI en el "detail" que ve el cliente
        opts["noprogress"] = True  # "quiet" no basta: la barra acaba en el log del servidor
        # Un directo no tiene duración: sin "!is_live" llenaría el disco.
        opts["match_filter"] = match_filter_func(f"duration <=? {MAX_DURATION_SECONDS} & !is_live")
        opts["postprocessors"] = [
            *opts.get("postprocessors", []),
            {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"},
        ]
        return opts


def fetch_song(
    url: str,
    platform: str,
    audio_format: AudioFormat,
    workdir: Path,
    data_dir: Path,
) -> Path:
    """Descarga una canción con etiquetas y portada dentro de `workdir`.

    Args:
        url: Enlace ya validado.
        platform: Nombre de la plataforma detectada.
        audio_format: Formato de salida.
        workdir: Carpeta temporal de la petición; el llamador la borra.
        data_dir: Carpeta persistente de donde se leen las cookies.

    Returns:
        Ruta del archivo de audio.

    Raises:
        DownloadFailed: Si no se obtuvo el audio.
        ConversionFailed: Si FFmpeg no pudo convertirlo.
    """
    console = Console(quiet=True)
    downloader = ApiDownloader(data_dir, console, Database(workdir / "umd.db", console))
    # YouTube responde 403 de forma esporádica; volver a extraer da un enlace nuevo.
    for _ in range(_ATTEMPTS_ON_403):
        result = downloader.download(url, Quality.AUDIO, workdir, platform, download_thumbnail=True)
        if result.success or "403" not in (result.error_message or ""):
            break

    if not result.success:
        message = result.error_message or "No se pudo descargar"
        raise DownloadFailed(message.splitlines()[0])
    path = result.file_path
    if path is None or not path.exists():
        minutes = MAX_DURATION_SECONDS // _SECONDS_PER_MINUTE
        raise DownloadFailed(f"No se obtuvo audio: ¿dura más de {minutes} minutos o es un directo?")

    if path.suffix.lower() != f".{audio_format.value}":
        conversion = AudioConverter(console).convert(path, audio_format)
        if not conversion.success:
            raise ConversionFailed(f"No se pudo convertir a {audio_format.value}")
        path.unlink()
        path = conversion.output_path

    title = result.title or "Sin título"
    metadata = AudioMetadata(
        title=title,
        artist=result.artist or "Desconocido",
        album=single_album(title),
        date=result.upload_date,
        cover_path=result.thumbnail_path,
    )
    if not MetadataHandler(console).embed_metadata(path, metadata):
        logger.warning("No se pudieron incrustar las etiquetas en %s", path.name)
    return path
