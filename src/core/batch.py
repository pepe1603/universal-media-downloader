"""
Descarga por lotes desde un archivo de texto con URLs.

Cada línea del archivo es una URL (se ignoran las líneas vacías y las que
empiezan por ``#``). Las URLs se validan y se descargan una a una con fallos
aislados, igual que las playlists.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from rich.console import Console

from src.core.downloader import DownloadResult, MediaDownloader, Quality
from src.core.playlist import (
    MAX_CONSECUTIVE_FAILURES,
    STATUS_ABORTED,
    STATUS_FAILED,
    STATUS_SKIPPED,
    STATUS_SUCCESS,
    EntryOutcome,
    PlaylistSummary,
    extract_playlist_id,
    has_video_reference,
)
from src.platforms.detector import Platform, PlatformDetector
from src.ui.validation import normalize_url

logger = logging.getLogger(__name__)

BATCH_FILE_SUFFIX = ".txt"
MAX_BATCH_ITEMS = 500
MAX_BATCH_FILE_BYTES = 1024 * 1024  # 1 MiB: de sobra para MAX_BATCH_ITEMS URLs
COMMENT_PREFIX = "#"


@dataclass
class BatchItem:
    """Una URL válida del lote."""
    index: int
    url: str
    platform: str

    @property
    def title(self) -> str:
        """Texto mostrado en progreso y resúmenes (la URL, aún sin título real)."""
        return self.url


@dataclass
class InvalidLine:
    """Línea del archivo que no se pudo usar."""
    line_number: int
    text: str
    reason: str


@dataclass
class BatchFile:
    """Resultado de leer un archivo de lote."""
    items: List[BatchItem] = field(default_factory=list)
    invalid: List[InvalidLine] = field(default_factory=list)
    duplicates: int = 0
    truncated: bool = False


class BatchFileError(Exception):
    """El archivo de lote no existe, no es legible o no es válido."""


def looks_like_batch_file(text: str) -> bool:
    """Indica si lo ingresado parece una ruta a un archivo de lote (``.txt``)."""
    return text.strip().strip("'\"").lower().endswith(BATCH_FILE_SUFFIX)


def _classify(line: str) -> tuple[Optional[str], Optional[str], str]:
    """Valida una línea y devuelve ``(url, plataforma, motivo_de_rechazo)``."""
    url = normalize_url(line)
    if url is None:
        return None, None, "URL no válida"
    info = PlatformDetector.detect(url)
    if not info.valid:
        return None, None, "plataforma no soportada"
    if info.platform == Platform.YOUTUBE and extract_playlist_id(url) and not has_video_reference(url):
        return None, None, "es una playlist: descárgala desde 'Descargar contenido'"
    return url, info.name, ""


def parse_batch_file(path: Path) -> BatchFile:
    """Lee un archivo de lote y valida sus URLs.

    Args:
        path: Ruta al archivo ``.txt`` (una URL por línea).

    Returns:
        BatchFile con las URLs válidas (sin duplicados) y las líneas rechazadas.

    Raises:
        BatchFileError: Si el archivo no existe, no es un ``.txt``, es demasiado
            grande o no se puede leer.
    """
    if path.suffix.lower() != BATCH_FILE_SUFFIX:
        raise BatchFileError(f"El archivo debe tener extensión {BATCH_FILE_SUFFIX}")
    if not path.is_file():
        raise BatchFileError(f"No existe el archivo: {path}")
    try:
        if path.stat().st_size > MAX_BATCH_FILE_BYTES:
            raise BatchFileError(f"El archivo supera {MAX_BATCH_FILE_BYTES // 1024} KiB")
        # utf-8-sig: tolera el BOM que añade el Bloc de notas de Windows.
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError as e:
        raise BatchFileError(f"No se pudo leer el archivo: {e}") from e

    batch = BatchFile()
    seen: set[str] = set()
    for line_number, raw in enumerate(lines, start=1):
        text = raw.strip()
        if not text or text.startswith(COMMENT_PREFIX):
            continue
        url, platform, reason = _classify(text)
        if url is None:
            batch.invalid.append(InvalidLine(line_number, text, reason))
            continue
        if url in seen:
            batch.duplicates += 1
            continue
        if len(batch.items) >= MAX_BATCH_ITEMS:
            batch.truncated = True
            break
        seen.add(url)
        batch.items.append(BatchItem(len(batch.items) + 1, url, platform))
    return batch


class BatchDownloader:
    """Descarga una lista de URLs una a una, aislando los fallos."""

    def __init__(self, downloader: MediaDownloader, console: Optional[Console] = None) -> None:
        self.downloader = downloader
        self.console = console or Console()

    def download_items(
        self,
        items: List[BatchItem],
        quality: Quality,
        output_dir: Path,
        download_thumbnail: bool = False,
        on_success: Optional[Callable[[DownloadResult], None]] = None,
        total: Optional[int] = None,
    ) -> PlaylistSummary:
        """Descarga los elementos del lote.

        Omite las URLs ya descargadas (si el archivo sigue existiendo), se detiene
        tras ``MAX_CONSECUTIVE_FAILURES`` fallos seguidos y ante Ctrl+C devuelve
        el resumen parcial.

        Args:
            items: URLs a procesar.
            quality: Calidad de descarga.
            output_dir: Carpeta base de salida (yt-dlp añade la subcarpeta de plataforma).
            download_thumbnail: Si debe descargar la miniatura.
            on_success: Callback tras cada descarga correcta (p. ej. conversión de audio).
            total: Total mostrado en el contador ``[i/total]`` (por defecto, len(items)).

        Returns:
            PlaylistSummary con el resultado de cada elemento.
        """
        summary = PlaylistSummary()
        total = total or len(items)
        consecutive_failures = 0

        for position, item in enumerate(items):
            label = f"[{item.index}/{total}] {item.platform}: {item.url}"

            existing = self.downloader.database.find_successful_download(item.url)
            if existing and Path(existing.file_path).exists():
                summary.outcomes.append(EntryOutcome(item, STATUS_SKIPPED, "ya descargado"))
                self.console.print(f"[dim]⏭ {label} — ya descargado[/dim]")
                continue

            self.console.print(f"\n[bold cyan]⬇ {label}[/bold cyan]")
            try:
                result = self.downloader.download(
                    url=item.url,
                    quality=quality,
                    output_path=output_dir,
                    platform=item.platform,
                    download_thumbnail=download_thumbnail,
                )
            except KeyboardInterrupt:
                summary.interrupted = True
                self._mark_remaining(summary, items[position:], "interrumpido por el usuario")
                self.console.print("\n[yellow]⚠ Descarga del lote interrumpida[/yellow]")
                break

            if result.success:
                consecutive_failures = 0
                summary.outcomes.append(EntryOutcome(item, STATUS_SUCCESS, result=result))
                if on_success is not None:
                    self._run_callback(on_success, result)
                continue

            consecutive_failures += 1
            reason = (result.error_message or "error desconocido").splitlines()[0]
            summary.outcomes.append(EntryOutcome(item, STATUS_FAILED, reason, result))
            self.console.print(f"[red]✗ Falló: {reason}[/red]")

            if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                summary.stopped_by_failures = True
                self._mark_remaining(
                    summary, items[position + 1:],
                    f"detenido tras {MAX_CONSECUTIVE_FAILURES} fallos seguidos",
                )
                self.console.print(
                    f"\n[red]✗ {MAX_CONSECUTIVE_FAILURES} fallos seguidos: se detiene el lote "
                    "(posible bloqueo, límite de peticiones o falta de cookies).[/red]"
                )
                break

        return summary

    def _run_callback(self, callback: Callable[[DownloadResult], None], result: DownloadResult) -> None:
        """Ejecuta el post-proceso de una descarga sin que sus errores detengan el lote."""
        try:
            callback(result)
        except (OSError, ValueError) as e:
            logger.exception("Falló el post-proceso de %s", result.file_path)
            self.console.print(f"[yellow]⚠ Post-proceso fallido: {e}[/yellow]")

    @staticmethod
    def _mark_remaining(summary: PlaylistSummary, remaining: List[BatchItem], reason: str) -> None:
        """Registra como no procesados los elementos restantes."""
        for item in remaining:
            summary.outcomes.append(EntryOutcome(item, STATUS_ABORTED, reason))
