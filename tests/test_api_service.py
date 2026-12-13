"""Tests del servicio de descarga de la API (sin red)."""

import shutil
import subprocess
from pathlib import Path

import pytest
from rich.console import Console

pytest.importorskip("fastapi")

from api import service  # noqa: E402
from api.service import (  # noqa: E402
    MAX_DURATION_SECONDS,
    ApiDownloader,
    DownloadFailed,
    fetch_song,
)
from src.core.converter import AudioFormat  # noqa: E402
from src.core.downloader import DownloadResult, Quality  # noqa: E402
from src.core.metadata import read_metadata  # noqa: E402
from src.storage.database import Database  # noqa: E402

URL = "https://youtu.be/dQw4w9WgXcQ"
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="requiere FFmpeg")


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def _fake_download(monkeypatch: pytest.MonkeyPatch, **result: object) -> None:
    """Sustituye la descarga por un MP3 y una portada generados localmente."""

    def download(self, url, quality, output_path, platform, download_thumbnail=False):
        song, cover = output_path / "Tema.mp3", output_path / "Tema.jpg"
        _ffmpeg("-f", "lavfi", "-i", "anullsrc", "-t", "0.2", str(song))
        _ffmpeg("-f", "lavfi", "-i", "color=red:s=16x16", "-frames:v", "1", str(cover))
        values = {"success": True, "file_path": song, "title": "Tema", "artist": "Autor"}
        return DownloadResult(**{**values, "thumbnail_path": cover, **result})

    monkeypatch.setattr(ApiDownloader, "download", download)


def _opts(tmp_path: Path) -> dict:
    console = Console(quiet=True)
    downloader = ApiDownloader(tmp_path, console, Database(tmp_path / "t.db", console))
    return downloader._get_ydl_opts(Quality.AUDIO, tmp_path, "YouTube", True)


def test_opts_limit_scope(tmp_path):
    opts = _opts(tmp_path)
    assert opts["playlistend"] == 1
    assert opts["noprogress"] is True
    assert opts["color"] == "never"
    assert opts["match_filter"]({"duration": MAX_DURATION_SECONDS + 1}) is not None
    assert opts["match_filter"]({"duration": 200}) is None
    keys = [p["key"] for p in opts["postprocessors"]]
    assert keys == ["FFmpegExtractAudio", "FFmpegThumbnailsConvertor"]


def test_opts_reject_live_streams(tmp_path):
    assert _opts(tmp_path)["match_filter"]({"is_live": True}) is not None


@needs_ffmpeg
def test_fetch_song_tags_mp3(monkeypatch, tmp_path):
    _fake_download(monkeypatch)
    path = fetch_song(URL, "YouTube", AudioFormat.MP3, tmp_path, tmp_path / "data")
    meta, has_cover = read_metadata(path)
    assert (path.suffix, meta.title, meta.album, has_cover) == (".mp3", "Tema", "Tema - Single", True)


@needs_ffmpeg
def test_fetch_song_converts_to_m4a(monkeypatch, tmp_path):
    _fake_download(monkeypatch)
    path = fetch_song(URL, "YouTube", AudioFormat.M4A, tmp_path, tmp_path / "data")
    meta, has_cover = read_metadata(path)
    assert (path.suffix, meta.title, has_cover) == (".m4a", "Tema", True)


def test_download_error_keeps_first_line(monkeypatch, tmp_path):
    failed = DownloadResult(success=False, error_message="boom\n💡 pista")
    monkeypatch.setattr(service.ApiDownloader, "download", lambda *a, **k: failed)
    with pytest.raises(DownloadFailed, match="^boom$"):
        fetch_song(URL, "YouTube", AudioFormat.MP3, tmp_path, tmp_path / "data")


def test_missing_file_is_failure(monkeypatch, tmp_path):
    ghost = DownloadResult(success=True, file_path=tmp_path / "no.mp3", title="Tema")
    monkeypatch.setattr(service.ApiDownloader, "download", lambda *a, **k: ghost)
    with pytest.raises(DownloadFailed, match="30 minutos"):
        fetch_song(URL, "YouTube", AudioFormat.MP3, tmp_path, tmp_path / "data")


@pytest.mark.parametrize(
    "error, calls", [("HTTP Error 403: Forbidden", 2), ("Video unavailable", 1)]
)
def test_only_403_is_retried(monkeypatch, tmp_path, error, calls):
    seen: list[int] = []

    def download(*args, **kwargs):
        seen.append(1)
        return DownloadResult(success=False, error_message=error)

    monkeypatch.setattr(service.ApiDownloader, "download", download)
    with pytest.raises(DownloadFailed, match=error):
        fetch_song(URL, "YouTube", AudioFormat.MP3, tmp_path, tmp_path / "data")
    assert len(seen) == calls


@needs_ffmpeg
def test_retry_after_403_succeeds(monkeypatch, tmp_path):
    _fake_download(monkeypatch)
    working = ApiDownloader.download
    replies = [DownloadResult(success=False, error_message="HTTP Error 403: Forbidden")]

    def flaky(*args, **kwargs):
        return replies.pop() if replies else working(*args, **kwargs)

    monkeypatch.setattr(service.ApiDownloader, "download", flaky)
    assert fetch_song(URL, "YouTube", AudioFormat.MP3, tmp_path, tmp_path / "data").exists()
