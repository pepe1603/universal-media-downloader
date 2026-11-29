from types import SimpleNamespace

import pytest
from src.core import batch as bt
from src.core.batch import (
    BatchDownloader,
    BatchFileError,
    BatchItem,
    looks_like_batch_file,
    parse_batch_file,
)
from src.core.downloader import DownloadResult, Quality
from src.storage.database import DownloadRecord

YT = "https://www.youtube.com/watch?v=abcdefghijk"
TT = "https://www.tiktok.com/@user/video/123"


def _write(tmp_path, text, name="lote.txt", encoding="utf-8"):
    path = tmp_path / name
    path.write_text(text, encoding=encoding)
    return path


def test_looks_like_batch_file():
    assert looks_like_batch_file("lista.txt")
    assert looks_like_batch_file(' "C:\\Users\\yo\\Lista.TXT" ')
    assert not looks_like_batch_file(YT)
    assert not looks_like_batch_file("lista.csv")


def test_parse_valid_invalid_comments_and_duplicates(tmp_path):
    path = _write(tmp_path, "\n".join([
        "# mis videos",
        "",
        YT,
        "  www.tiktok.com/@user/video/123  ",   # sin esquema: se normaliza
        YT,                                     # duplicada
        "https://evil.com/video",
        "no es una url",
        "https://www.youtube.com/playlist?list=PLabc123",
        "https://www.youtube.com/watch?v=abcdefghijk&list=PLabc123",  # video + lista: válido
    ]))
    batch = parse_batch_file(path)
    assert [i.url for i in batch.items] == [
        YT, "https://www.tiktok.com/@user/video/123",
        "https://www.youtube.com/watch?v=abcdefghijk&list=PLabc123",
    ]
    assert [i.index for i in batch.items] == [1, 2, 3]
    assert [i.platform for i in batch.items] == ["YouTube", "TikTok", "YouTube"]
    assert batch.duplicates == 1
    assert [(x.line_number, x.reason) for x in batch.invalid] == [
        (6, "plataforma no soportada"),
        (7, "URL no válida"),
        (8, "es una playlist: descárgala desde 'Descargar contenido'"),
    ]


def test_parse_tolerates_windows_bom_and_crlf(tmp_path):
    path = tmp_path / "lote.txt"
    path.write_bytes(f"{YT}\r\n{TT}\r\n".encode("utf-8-sig"))
    assert [i.url for i in parse_batch_file(path).items] == [YT, TT]


def test_parse_truncates(tmp_path, monkeypatch):
    monkeypatch.setattr(bt, "MAX_BATCH_ITEMS", 2)
    urls = [f"https://www.tiktok.com/@u/video/{i}" for i in range(4)]
    batch = parse_batch_file(_write(tmp_path, "\n".join(urls)))
    assert batch.truncated and len(batch.items) == 2


@pytest.mark.parametrize("setup", ["missing", "wrong_suffix", "too_big", "directory"])
def test_parse_errors(tmp_path, monkeypatch, setup):
    if setup == "missing":
        path = tmp_path / "no.txt"
    elif setup == "wrong_suffix":
        path = _write(tmp_path, YT, name="lote.csv")
    elif setup == "too_big":
        monkeypatch.setattr(bt, "MAX_BATCH_FILE_BYTES", 10)
        path = _write(tmp_path, YT)
    else:
        path = tmp_path / "carpeta.txt"
        path.mkdir()
    with pytest.raises(BatchFileError):
        parse_batch_file(path)


class FakeDownloader:
    """Sustituye a MediaDownloader: resultados programados por URL."""

    def __init__(self, db, outcomes, tmp_path):
        self.database = db
        self.cookie_manager = SimpleNamespace(get_ydl_opts=lambda _p: {})
        self.outcomes = outcomes
        self.calls = []
        self.tmp_path = tmp_path

    def download(self, url, quality, output_path, platform, download_thumbnail=False):
        self.calls.append((url, platform))
        outcome = self.outcomes.get(url, "ok")
        if outcome == "interrupt":
            raise KeyboardInterrupt
        if outcome == "ok":
            f = self.tmp_path / f"{len(self.calls)}.mp4"
            f.write_bytes(b"x")
            return DownloadResult(success=True, file_path=f, title="t")
        return DownloadResult(success=False, error_message=f"{outcome}\nmás detalle")


def _items(n):
    return [BatchItem(i, f"https://www.tiktok.com/@u/video/{i}", "TikTok") for i in range(1, n + 1)]


@pytest.fixture
def bd(db, console, tmp_path):
    def make(outcomes=None):
        return BatchDownloader(FakeDownloader(db, outcomes or {}, tmp_path), console)
    return make


def test_one_failure_does_not_stop_the_rest(bd, tmp_path):
    items = _items(3)
    d = bd({items[1].url: "HTTP 404"})
    summary = d.download_items(items, Quality.RECOMMENDED, tmp_path)
    assert [o.status for o in summary.outcomes] == ["success", "failed", "success"]
    assert summary.failed[0].message == "HTTP 404"
    assert d.downloader.calls[0] == (items[0].url, "TikTok")


def test_skips_already_downloaded(bd, db, tmp_path):
    items = _items(2)
    existing = tmp_path / "old.mp4"
    existing.write_bytes(b"x")
    db.add_download(DownloadRecord(
        id=None, date="2026-01-01", platform="TikTok", title="t",
        url=items[0].url, format="mp4", file_path=str(existing), duration=1, status="success",
    ))
    d = bd()
    summary = d.download_items(items, Quality.RECOMMENDED, tmp_path)
    assert [o.status for o in summary.outcomes] == ["skipped", "success"]
    assert len(d.downloader.calls) == 1


def test_stops_after_consecutive_failures(bd, tmp_path):
    items = _items(bt.MAX_CONSECUTIVE_FAILURES + 2)
    d = bd({i.url: "HTTP 429" for i in items})
    summary = d.download_items(items, Quality.RECOMMENDED, tmp_path)
    assert summary.stopped_by_failures
    assert len(summary.failed) == bt.MAX_CONSECUTIVE_FAILURES
    assert len(summary.aborted) == 2


def test_keyboard_interrupt_returns_partial_summary(bd, tmp_path):
    items = _items(3)
    summary = bd({items[1].url: "interrupt"}).download_items(items, Quality.RECOMMENDED, tmp_path)
    assert summary.interrupted
    assert [o.status for o in summary.outcomes] == ["success", "aborted", "aborted"]


def test_callback_errors_are_isolated(bd, tmp_path):
    calls = []

    def on_success(result):
        calls.append(result)
        raise OSError("ffmpeg roto")

    summary = bd().download_items(_items(2), Quality.AUDIO, tmp_path, on_success=on_success)
    assert len(summary.succeeded) == 2 and len(calls) == 2
