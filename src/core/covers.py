"""
Completar portadas de una biblioteca de audio ya descargada.

Busca la carátula en la búsqueda pública de iTunes (envía artista y título a
Apple) y la incrusta con MetadataHandler.
"""

import json
import logging
import re
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from urllib.parse import urlencode, urlparse

from rich.console import Console

from src.core.converter import AudioFormat
from src.core.metadata import (
    EMBED_ERRORS,
    MetadataHandler,
    read_metadata,
    single_album,
)

logger = logging.getLogger(__name__)

SEARCH_URL = "https://itunes.apple.com/search"
ARTWORK_HOST_SUFFIX = ".mzstatic.com"
ARTWORK_SIZE = "600x600bb"
MAX_COVER_BYTES = 5 * 1024 * 1024
SEARCH_LIMIT = 10
TIMEOUT_SECONDS = 15
# iTunes admite unas 20 búsquedas por minuto.
SECONDS_BETWEEN_SEARCHES = 3.0
RATE_LIMIT_CODES = (403, 429)
MAX_CONSECUTIVE_NETWORK_ERRORS = 5
JPEG_MAGIC = b"\xff\xd8\xff"

_CHANNEL_SUFFIX = re.compile(r"\s*(- topic|vevo)$", re.IGNORECASE)
_BRACKETS = re.compile(r"\([^)]*\)|\[[^\]]*\]|【[^】]*】")


@dataclass
class CoverSummary:
    """Resultado de completar portadas."""

    covers: int = 0
    albums: int = 0
    not_found: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    stopped: str = ""


def list_audio_files(folder: Path) -> list[Path]:
    """Archivos de audio de una carpeta y sus subcarpetas, ordenados."""
    suffixes = {f".{fmt.value}" for fmt in AudioFormat}
    return sorted(p for p in folder.rglob("*") if p.suffix.lower() in suffixes and p.is_file())


def _normalize(text: str) -> str:
    """Minúsculas, sin acentos ni signos, para comparar nombres."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    kept = (c if c.isalnum() else " " for c in decomposed if not unicodedata.combining(c))
    return " ".join("".join(kept).split())


def search_term(title: str, artist: str) -> str:
    """Texto de búsqueda sin el ruido típico de los títulos de YouTube."""
    # «(Official Video)», «[id]», «(Letra)»… hacen que iTunes no devuelva nada.
    title = " ".join(_BRACKETS.sub(" ", title).split()) or title
    artist = _CHANNEL_SUFFIX.sub("", artist).strip()
    # Con «Artista - Canción» el canal suele ser una discográfica: sobra.
    if " - " in title or artist == "Desconocido" or _normalize(artist) in _normalize(title):
        return title
    return f"{artist} {title}"


def pick_artwork(results: list[dict], term: str, album: str = "") -> Optional[str]:
    """URL de la mejor carátula cuyo artista y canción están en ``term``.

    Entre las coincidencias prefiere el álbum que ya tiene el archivo y después
    la versión que no añade «(Remix)», «(Live)»… Ante la duda no devuelve nada:
    una portada equivocada es peor que ninguna.
    """
    haystack = f" {_normalize(term)} "
    wanted_album = _normalize(album)
    matches = []
    for result in results:
        name = result.get("trackName", "")
        track = _normalize(_BRACKETS.sub(" ", name))
        artist = _normalize(re.split(r",|&| feat\.? ", result.get("artistName", ""))[0])
        url = result.get("artworkUrl100")
        if url and track and artist and f" {track} " in haystack and f" {artist} " in haystack:
            rank = (
                _normalize(result.get("collectionName", "")) != wanted_album,
                f" {_normalize(name)} " not in haystack,
            )
            matches.append((rank, url))
    if not matches:
        return None
    return min(matches, key=lambda match: match[0])[1].replace("100x100bb", ARTWORK_SIZE)


def _get(url: str) -> bytes:
    """Descarga una URL https con límite de tamaño."""
    with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
        data = response.read(MAX_COVER_BYTES + 1)
    if len(data) > MAX_COVER_BYTES:
        raise ValueError("respuesta demasiado grande")
    return data


def fetch_cover(term: str, album: str = "") -> Optional[bytes]:
    """Busca ``term`` en iTunes y devuelve la carátula JPEG, o None si no hay."""
    query = urlencode({"term": term, "media": "music", "entity": "song", "limit": SEARCH_LIMIT})
    results = json.loads(_get(f"{SEARCH_URL}?{query}")).get("results", [])
    url = pick_artwork(results, term, album)
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme != "https" or not (parsed.hostname or "").endswith(ARTWORK_HOST_SUFFIX):
        return None
    data = _get(url)
    return data if data.startswith(JPEG_MAGIC) else None


def complete_covers(files: list[Path], console: Console, replace: bool = False) -> CoverSummary:
    """Incrusta carátulas y separa el álbum «Single» en un álbum por canción.

    Args:
        files: Archivos de audio a revisar.
        console: Consola donde informar el avance.
        replace: Si True, también cambia las carátulas que ya existen.

    Returns:
        Resumen de lo hecho. Ctrl+C o el límite de Apple detienen el proceso;
        al repetirlo (sin ``replace``) sigue con lo que falta.
    """
    summary = CoverSummary()
    handler = MetadataHandler(Console(quiet=True))
    network_errors = 0
    last_search = 0.0

    with tempfile.TemporaryDirectory() as temp:
        cover_path = Path(temp) / "cover.jpg"
        try:
            for index, path in enumerate(files, 1):
                console.print(f"{index}/{len(files)} {path.name}", markup=False, highlight=False)
                try:
                    metadata, has_cover = read_metadata(path)
                except EMBED_ERRORS:
                    logger.exception("No se pudo leer %s", path)
                    summary.failed.append(path.name)
                    continue

                old_album = metadata.album
                if old_album in ("", "Single"):
                    metadata.album = single_album(metadata.title)

                if replace or not has_cover:
                    time.sleep(max(0.0, last_search + SECONDS_BETWEEN_SEARCHES - time.monotonic()))
                    last_search = time.monotonic()
                    data = None
                    try:
                        data = fetch_cover(search_term(metadata.title, metadata.artist), old_album)
                        network_errors = 0
                    except urllib.error.HTTPError as e:
                        if e.code in RATE_LIMIT_CODES:
                            summary.stopped = "Apple limitó las búsquedas; repite en unos minutos"
                            break
                        network_errors += 1
                    except (OSError, ValueError):
                        logger.exception("Fallo de red con %s", path)
                        network_errors += 1
                    if data:
                        cover_path.write_bytes(data)
                        metadata.cover_path = cover_path
                    else:
                        summary.not_found.append(path.name)

                if metadata.cover_path or metadata.album != old_album:
                    if handler.embed_metadata(path, metadata):
                        summary.covers += metadata.cover_path is not None
                        summary.albums += metadata.album != old_album
                    else:
                        summary.failed.append(path.name)

                if network_errors >= MAX_CONSECUTIVE_NETWORK_ERRORS:
                    summary.stopped = "Demasiados fallos de red seguidos"
                    break
        except KeyboardInterrupt:
            summary.stopped = "Interrumpido"

    return summary
